"""
Router Compare — /api/generate/compare
========================================
Génération de tableaux comparatifs multi-groupes (candidats / sociétés / contrats…).

**Le template Excel est FACULTATIF.** Les critères de comparaison (les colonnes) peuvent venir,
par ordre de priorité :
  1. des **en-têtes de la ligne 1 d'un template .xlsx** fourni (sa mise en forme est conservée) ;
  2. d'une **saisie libre** (un critère par ligne dans l'UI) ;
  3. à défaut, d'une **déduction par l'IA** à partir des documents eux-mêmes.

**Le format de sortie se choisit APRÈS la génération**, sans relancer l'IA : les valeurs
extraites sont conservées et rendues à la demande en `xlsx` · `pdf` · `docx` · `md`.

⚠️ Orientation du tableau volontairement différente selon le format :
  • `xlsx` = convention tableur → **1 ligne par groupe**, 1 colonne par critère (triable/filtrable) ;
  • `md` / `pdf` / `docx` = lecture comparative → **1 ligne par critère**, 1 colonne par groupe
    (les critères sont nombreux, les groupes peu : c'est ce sens qui se lit en portrait).

Endpoints :
  POST /generate/compare                 → lance la comparaison
  POST /generate/compare/criteres        → propose des critères à partir de documents
  GET  /generate/compare/stream/{id}     → flux SSE de progression
  GET  /generate/compare/resultat/{id}   → tableau extrait (JSON + Markdown)
  GET  /generate/compare/download/{id}   → télécharge (?format=xlsx|pdf|docx|md)
"""

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import asyncio
import json
import re
import uuid
from collections import OrderedDict
from datetime import datetime
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from services.ollama_service import ErreurGeco
from models.config import Config
from models.document import Document
from models.job import Job
from models.template import Template
from services.classement import ajouter_feuille_classement, calculer as calculer_classement, classement_markdown
from services.fiches_candidats import ajouter_feuille_fiches, ajouter_fiches_docx, fiches_markdown
from services.recommandation_comparatif import (
    ajouter_feuille_recommandation, ajouter_recommandation_docx, recommandation_markdown,
)
from services import cause_echec_ia, modeles_externes, prompts, runtime_config
from services.ollama_service import OllamaService
from utils.contexte_ia import assembler_documents

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()

# L'état d'une comparaison vit EN BASE (table `jobs`), plus en mémoire. Le calcul tourne dans le
# worker durable (job `comparatif`, services/compare_jobs.py) et écrit sa progression dans
# `jobs.resultat["events"]`. Avant (18/09/2026) : un dict par process uvicorn — avec `--workers 2`,
# le suivi ou le téléchargement tombait une fois sur deux sur l'autre process (« Job introuvable »),
# et ce dict n'était jamais purgé.
#   jobs.parametres = {groupes: [{nom, document_ids}], template_id, colonnes, model, instructions, synthese}
#   jobs.resultat   = {events: [...], colonnes, groupes: [{nom, valeurs, echec_ia?}], synthese,
#                      criteres_par_defaut, groupes_en_echec}

# Rendus déjà produits (xlsx/pdf/docx/md) : purement dérivés de `jobs.resultat`, donc un simple
# cache LRU borné par process suffit — un process qui ne l'a pas le recalcule sans relancer l'IA.
_RENDUS_MAX = 32
_rendus: "OrderedDict[tuple[str, str, int], bytes]" = OrderedDict()

# Valeur inscrite quand l'IA n'a PAS pu extraire un groupe (réponse sans JSON exploitable). Distincte
# de « N/A », qui veut dire « information absente des documents » : les confondre faisait passer un
# échec de l'IA pour un tableau rempli (même classe de bug que l'enrichissement vide du 16/09).
VALEUR_ECHEC_IA = "⚠ Échec de l'IA"

MAX_CHARS_PAR_DOC = 20_000    # Tronquer les gros docs pour tenir dans le contexte
# Plafond de l'analyse d'un groupe. Le budget RÉEL est dérivé de `num_ctx` (`_budget_analyse`) :
# 60 000 caractères ≈ 15-17 k tokens débordaient un contexte de 16 384, et Ollama coupe alors le
# DÉBUT du prompt — nom du candidat et début de son offre perdus en silence (constat du 11/10/2026).
BUDGET_ANALYSE = 60_000
CHARS_PAR_TOKEN = 3           # français, estimation prudente (cf. grille_analyse.BUDGET_CRITERE)
TOKENS_CADRE = 700            # consigne fixe + format JSON
TOKENS_REPONSE_PAR_COLONNE = 120
BUDGET_CRITERES = 24_000      # Contexte max pour la déduction des critères
MAX_COLONNES = 25

FORMATS = ("xlsx", "pdf", "docx", "md")

# Dernier recours si l'IA ne propose rien d'exploitable : des critères assez génériques pour
# que la comparaison aboutisse quand même (le but du template facultatif est de ne JAMAIS bloquer).
COLONNES_FALLBACK = [
    "Objet",
    "Points clés",
    "Chiffres clés",
    "Dates importantes",
    "Points d'attention",
]


class GroupeRequest(BaseModel):
    nom: str = Field(..., min_length=1, description="Nom du candidat / société / contrat")
    document_ids: list[str] = Field(..., min_items=1)


class CompareRequest(BaseModel):
    groupes: list[GroupeRequest] = Field(..., min_items=2, description="Au moins 2 groupes")
    template_id: str | None = Field(default=None, description="Template Excel — FACULTATIF")
    colonnes: list[str] | None = Field(default=None, description="Critères saisis à la main")
    model: str | None = Field(default=None)
    instructions: str | None = Field(default=None, description="Instructions supplémentaires pour le LLM")
    synthese: bool = Field(default=True, description="Ajouter un commentaire IA des écarts")
    fiches: bool = Field(default=True, description="Fiche points forts / faibles par candidat")
    documents_marche: list[str] = Field(
        default_factory=list, description="Documents du marché (CCTP, règlement) : exigences confrontées aux offres")
    grille_correction: "GrilleCorrection | None" = Field(
        default=None, description="Grille d'analyse corrigée avant lancement (critères, pondérations, barème)")


class CritereCorrige(BaseModel):
    ligne: int
    nom: str | None = None
    points: float | None = None
    actif: bool = True


class NiveauBareme(BaseModel):
    note: float
    libelle: str


class GrilleCorrection(BaseModel):
    """Ce que l'utilisateur a corrigé dans la grille détectée — appliqué par `appliquer_correction`."""
    criteres: list[CritereCorrige] | None = None
    bareme: list[NiveauBareme] | None = Field(default=None, description="[] = retirer le barème lu")
    note_max: float | None = Field(default=None, gt=0, le=1000)


CompareRequest.model_rebuild()


class CriteresRequest(BaseModel):
    """Demande de proposition de critères de comparaison à partir de documents."""
    document_ids: list[str] = Field(..., min_items=1)
    instructions: str | None = Field(default=None)
    model: str | None = Field(default=None)


# ─── Utilitaires ─────────────────────────────────────────────────────────────


def message_attente(pause: bool) -> str:
    """
    Motif d'une comparaison en attente, affiché dans « Comparatif — progression ».
    02/11/2026 : « d'autres tâches IA passent avant » s'affichait pendant DEUX JOURS alors que
    rien ne tournait — une pause IA oubliée retenait tout. La pause se dit désormais en clair.
    """
    # Depuis la décision 2 (même jour) la pause ne retient plus « Créer » : en pause, ce qui attend
    # encore devant, ce sont d'autres demandes de « Créer » ou des tâches déjà lancées.
    if pause:
        return ("En file d'attente — l'IA est en pause pour les tâches de fond ; "
                "la comparaison passe devant elles et démarre dès qu'un créneau se libère…")
    # Neutre : le panneau de file (FileIA) donne la VRAIE raison ; affirmer « d'autres tâches passent
    # avant » était faux quand la tâche démarrait 0,4 s plus tard (capture du 02/11/2026, 18:45).
    return "En attente de démarrage…"


def _valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(val)
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def _nettoyer_colonnes_sans_plafond(colonnes: list[str] | None) -> list[str]:
    """Nettoie une liste de critères : trim, non vides, dédupliqués (sans plafond)."""
    propres: list[str] = []
    vus: set[str] = set()
    for c in colonnes or []:
        if not isinstance(c, str):
            continue
        nom = " ".join(c.split()).strip()
        if not nom or nom.lower() in vus:
            continue
        vus.add(nom.lower())
        propres.append(nom)
    return propres


def _nettoyer_colonnes(colonnes: list[str] | None) -> list[str]:
    """Nettoie une liste de critères : trim, non vides, dédupliqués, plafonnés."""
    return _nettoyer_colonnes_sans_plafond(colonnes)[:MAX_COLONNES]


def _lire_colonnes_template(chemin: Path) -> list[str]:
    """En-têtes de la ligne 1 du template Excel ([] si elle ne porte qu'un titre — cf. entetes_ligne_1)."""
    from services.grille_analyse import entetes_ligne_1
    return entetes_ligne_1(chemin)


def _contexte_documents(docs: list[Document], budget: int) -> str:
    """Concatène le texte extrait des documents dans la limite d'un budget de caractères."""
    return assembler_documents(
        docs, budget, entete=lambda d: f"\n--- {d.nom} ---\n", nettoyer=True,
        plafond_par_doc=MAX_CHARS_PAR_DOC, marque_plafond="\n[tronqué]", marque_budget="\n[tronqué]",
        vide="(aucun document disponible)",
    )


def _budget_analyse(instructions: str | None, colonnes: list[str], exigences: str | None = None) -> int:
    """
    Caractères de documents par groupe pour que le prompt ENTIER tienne dans `num_ctx` : on retire
    le cadre, la réponse attendue (≈ 120 tokens par critère), les consignes (présentes deux fois) et
    les exigences du marché. `num_ctx` = 0 (défaut du serveur, inconnu) → hypothèse prudente de 8 192.
    """
    num_ctx = runtime_config.num_ctx() or 8192
    tokens_consignes = (2 * len(instructions or "") + len(exigences or "")) // CHARS_PAR_TOKEN
    reserve = TOKENS_CADRE + TOKENS_REPONSE_PAR_COLONNE * max(len(colonnes), 1) + tokens_consignes
    return max(6_000, min(BUDGET_ANALYSE, (num_ctx - reserve) * CHARS_PAR_TOKEN))


def _part_lue(docs: list[Document], budget: int) -> int:
    """Pourcentage du texte des documents qui tient dans le budget (affiché : « offre lue à 62 % »)."""
    total = sum(len((d.texte_extrait or "").strip()) for d in docs)
    if not total:
        return 100
    lus, reste = 0, budget
    for d in docs:
        texte = (d.texte_extrait or "").strip()
        if not texte or reste <= 0:
            continue
        n = min(len(texte), MAX_CHARS_PAR_DOC, reste)
        lus += n
        reste -= n + len(d.nom) + 10
    return min(100, round(100 * lus / total))


async def _charger_documents(document_ids: list[str]) -> list[Document]:
    """Charge des documents par lot (session courte, appelable depuis une tâche de fond)."""
    from database import AsyncSessionLocal

    doc_uuids = [uuid.UUID(did) for did in document_ids if _valid_uuid(did)]
    if not doc_uuids:
        return []
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Document).where(Document.id.in_(doc_uuids)))
        return list(result.scalars().all())


# ─── Appels IA ───────────────────────────────────────────────────────────────


@avec_usage("analyse")
async def _deduire_colonnes(
    docs: list[Document],
    instructions: str | None,
    model: str,
    ollama: OllamaService,
) -> tuple[list[str], bool]:
    """
    Demande au LLM de proposer les critères de comparaison pertinents pour ces documents.
    Rend `(colonnes, par_defaut)` : `par_defaut=True` quand l'IA n'a rien proposé d'exploitable et
    qu'on retombe sur COLONNES_FALLBACK — à dire à l'utilisateur plutôt qu'à lui cacher.
    """
    contexte = _contexte_documents(docs, BUDGET_CRITERES)
    # Les consignes passent EN TÊTE, comme pour l'analyse. Le 02/11/2026, un prompt structuré de
    # 3 000 caractères (Rôle / Tâche / Format…) collé APRÈS « retourne uniquement un tableau JSON »
    # prenait le dessus : le modèle rédigeait l'analyse au lieu de lister les critères, et l'on
    # retombait sur les critères génériques — que l'analyse ne savait ensuite plus remplir.
    consignes = (
        "=== CONSIGNES DE L'ANALYSTE (contexte seulement) ===\n"
        f"{instructions.strip()}\n"
        "Ces consignes servent à choisir les critères. Si elles listent déjà des critères, des points "
        "à comparer ou une grille, REPRENDS-LES (libellés courts). N'applique pas ici leur format de "
        "réponse : n'évalue rien, ne rédige rien.\n\n"
    ) if instructions and instructions.strip() else ""

    # Format JSON EN FIN de prompt (ancrage voulu) : le cadre « donnée non fiable » part en message système.
    prompt = prompts.rendre("comparatif.criteres", consignes=consignes, contexte=contexte)   # registre (prompts A3c)

    for essai in range(1, ESSAIS_ANALYSE + 1):
        try:
            reponse = await ollama.generate(prompt, model=model, format="json", num_predict=TOKENS_CRITERES_MAX,
                                           system=prompts.CADRE_DONNEE)
        except ErreurGeco:
            raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
        except Exception as e:  # noqa: BLE001 — appel KO : repli explicite ci-dessous
            log.warning("Déduction des critères impossible", erreur=str(e) or type(e).__name__)
            return list(COLONNES_FALLBACK), True
        colonnes = _nettoyer_colonnes(_lire_criteres(reponse))
        if colonnes:
            return colonnes, False
        log.warning("Critères : aucune liste exploitable dans la réponse de l'IA", modele=model,
                    essai=essai, longueur=len(reponse or ""))   # jamais le contenu (offres confidentielles)
    return list(COLONNES_FALLBACK), True


def _lire_criteres(reponse: str) -> list[str]:
    """Liste de critères : `{"criteres": [...]}`, un tableau nu, ou la 1re liste de chaînes d'un objet."""
    match = re.search(r"[\[{].*[\]}]", reponse or "", re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(), strict=False)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        listes = [v for v in data.values() if isinstance(v, list)]
        data = listes[0] if listes else []
    return [str(c) for c in data if isinstance(c, (str, int, float)) and str(c).strip()] if isinstance(data, list) else []


@avec_usage("analyse")
async def _analyser_groupe(
    nom_groupe: str,
    docs: list[Document],
    colonnes: list[str],
    instructions: str | None,
    model: str,
    ollama: OllamaService,
    exigences: str | None = None,
    causes: list[str] | None = None,
) -> tuple[dict[str, str], bool]:
    """
    Appelle le LLM pour extraire les valeurs des colonnes pour un groupe.
    Rend `({colonne: valeur}, ok)`. Si l'IA n'a rien rendu d'exploitable, `ok=False` et chaque
    cellule vaut VALEUR_ECHEC_IA — jamais « N/A », qui signifie « absent des documents ».
    `exigences` = extraits des documents du marché (CCTP, règlement) à confronter à l'offre.
    """
    contexte_docs = _contexte_documents(docs, _budget_analyse(instructions, colonnes, exigences))
    bloc_exigences = (
        "=== EXIGENCES DU MARCHÉ (extraits du CCTP / règlement de consultation) ===\n"
        f"{exigences}\n"
        "Pour chaque champ, dis si l'offre répond à ces exigences, y répond en partie, ou n'en dit rien.\n\n"
    ) if exigences else ""
    colonnes_str = ", ".join(f'"{c}"' for c in colonnes)
    # Les consignes de l'utilisateur viennent EN TÊTE (rôle, règles, barème) et sont rappelées à la
    # fin. Avant le 11/10/2026, elles suivaient « Ne retourne que le JSON » : un prompt riche
    # (étapes, tableaux Markdown) contredisait le format et l'extraction échouait.
    consignes = (
        "=== CONSIGNES DE L'ANALYSTE ===\n"
        "Elles portent sur le CONTENU des valeurs (rôle, règles, barème). Le FORMAT de ta réponse "
        "reste l'objet JSON demandé plus bas : pas de titres, pas de tableau, pas de texte autour.\n"
        f"{instructions.strip()}\n\n"
    ) if instructions and instructions.strip() else ""
    rappel = (
        "\nApplique les consignes de l'analyste données en tête au CONTENU de chaque valeur ; "
        "la réponse reste uniquement cet objet JSON."
    ) if consignes else ""

    # Les consignes sont EN TÊTE et le format JSON EN FIN de prompt (ancrage voulu, cf. tests) : le cadre
    # « donnée non fiable » part donc dans le message système, pas collé au bout du prompt.
    prompt = prompts.rendre(   # registre (prompts A3c)
        "comparatif.colonnes", consignes=consignes, bloc_exigences=bloc_exigences, nom_groupe=nom_groupe,
        contexte_docs=contexte_docs, champs="\n".join(f'  "{c}": "valeur"' for c in colonnes),
        colonnes_str=colonnes_str, rappel=rappel)

    # Sortie JSON imposée + second essai (02/11/2026) : sans cela, un candidat sur deux tombait
    # en « Échec de l'IA » d'un tirage à l'autre — même cause que « Faire relire par l'IA ».
    # `causes` (facultatif) reçoit la raison LISIBLE de chaque essai raté (cause_echec_ia, 04/11/2026).
    options = None
    for essai in range(1, ESSAIS_ANALYSE + 1):
        try:
            reponse = await ollama.generate(prompt, model=model, format="json", num_predict=plafond_valeurs(len(colonnes)),
                                           system=prompts.CADRE_DONNEE,
                                           **({"options": options} if options else {}))
        except ErreurGeco:
            raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
        except Exception as e:  # noqa: BLE001 — appel KO : échec explicite ci-dessous
            cause = cause_echec_ia.cause_erreur(e)
            log.warning("Comparatif : extraction IA impossible", cause=cause, erreur=str(e) or type(e).__name__)
            if causes is not None:
                causes.append(cause)
            if cause == cause_echec_ia.BOUCLE and essai < ESSAIS_ANALYSE:
                options = cause_echec_ia.OPTIONS_ANTI_BOUCLE   # nouveau tirage qui pénalise la répétition
                continue
            return {c: VALEUR_ECHEC_IA for c in colonnes}, False
        valeurs = _lire_valeurs(reponse, colonnes)
        if valeurs is not None:
            return valeurs, True
        cause = cause_echec_ia.cause_reponse(reponse)
        if causes is not None:
            causes.append(cause)
        # Jamais le contenu (offres confidentielles) : la forme seulement.
        log.warning("Comparatif : aucune valeur exploitable dans la réponse de l'IA", modele=model,
                    essai=essai, longueur=len(reponse or ""), cause=cause,
                    finit_par_accolade=(reponse or "").rstrip().endswith("}"))
    return {c: VALEUR_ECHEC_IA for c in colonnes}, False


ESSAIS_ANALYSE = 2
# Plafonds de réponse (tokens) des appels du comparatif classique — même raison que la grille
# d'analyse (01/10/2026) : sans plafond, un prompt qui remplit le contexte peut faire écrire le
# modèle sans fin. Larges pour leur usage : une liste de critères, un JSON de valeurs par candidat,
# quelques puces sur les écarts.
TOKENS_CRITERES_MAX = 1_000
TOKENS_VALEURS_MAX = 2_000          # plancher ; + TOKENS_PAR_COLONNE par critère au-delà
TOKENS_PAR_COLONNE = 150
TOKENS_ECARTS_MAX = 1_500



def plafond_valeurs(nb_colonnes: int) -> int:
    """Plafond de la réponse « valeurs d'un candidat » : un JSON coupé en route serait un « Échec de
    l'IA », donc il grandit avec le nombre de critères (150 tokens chacun), sans descendre sous 2 000."""
    return max(TOKENS_VALEURS_MAX, TOKENS_PAR_COLONNE * nb_colonnes)


def _en_cellule(valeur) -> str:
    """Une valeur rendue en liste ou en objet devient une cellule lisible, pas un repr Python."""
    if isinstance(valeur, list):
        return " ; ".join(_en_cellule(v) for v in valeur if str(v).strip())
    if isinstance(valeur, dict):
        return " ; ".join(f"{k} : {_en_cellule(v)}" for k, v in valeur.items())
    return str(valeur)


def _lire_valeurs(reponse: str, colonnes: list[str]) -> dict[str, str] | None:
    """`{colonne: valeur}` lu dans la réponse, ou None si inexploitable (retours à la ligne bruts tolérés)."""
    match = re.search(r"\{.*\}", reponse or "", re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(), strict=False)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    # Le modèle enveloppe parfois sa réponse ({"Candidat X": {...}}, {"criteres": {...}}) : on déballe.
    for _ in range(2):
        if any(_cle(k) in {_cle(c) for c in colonnes} for k in data) or len(data) != 1:
            break
        seul = next(iter(data.values()))
        if not isinstance(seul, dict):
            break
        data = seul
    # Clés rapprochées sans casse, accents ni ponctuation (« Points d'attention » = « points_attention »).
    par_cle = {_cle(k): v for k, v in data.items()}
    trouvees = {c: par_cle[_cle(c)] for c in colonnes if _cle(c) in par_cle}
    if not trouvees:
        return None
    return {c: _en_cellule(trouvees.get(c, "N/A")) for c in colonnes}


def _cle(texte) -> str:
    """Clé de rapprochement : minuscules, sans accents, lettres et chiffres seulement."""
    import unicodedata
    sans_accents = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", sans_accents.lower())


@avec_usage("analyse")
async def _synthetiser_ecarts(
    colonnes: list[str],
    groupes_data: list[dict],
    instructions: str | None,
    model: str,
    ollama: OllamaService,
) -> str | None:
    """
    Commente les ÉCARTS entre les groupes — le tableau seul ne dit pas OÙ sont les différences.
    Renvoie du Markdown (liste à puces) ou None si l'appel échoue.
    """
    tableau = _construire_markdown(colonnes, groupes_data, synthese=None, titre=None)
    instructions_str = f"\nAttentes de l'utilisateur : {instructions}" if instructions else ""

    prompt = prompts.rendre_cadre("comparatif.ecarts", tableau=tableau, attentes=instructions_str)   # registre (prompts A3c)

    try:
        reponse = await ollama.generate(prompt, model=model, num_predict=TOKENS_ECARTS_MAX)
        texte = (reponse or "").strip()
        return texte or None
    except ErreurGeco:
        raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
    except Exception as e:
        log.warning("Synthèse des écarts impossible", erreur=str(e))
        return None


# ─── Rendus (Markdown / Excel / Word / PDF) ──────────────────────────────────


def _md_cell(valeur) -> str:
    """Échappe une valeur pour une cellule de tableau Markdown."""
    texte = str(valeur if valeur is not None else "").replace("|", "\\|")
    texte = " ".join(texte.split("\n")).strip()
    return texte or "—"


def _construire_markdown(
    colonnes: list[str],
    groupes_data: list[dict],
    synthese: str | None = None,
    titre: str | None = "Tableau comparatif",
    classement: dict | None = None,
    recommandation: dict | None = None,
    saut_de_page: bool = False,
) -> str:
    """
    Tableau Markdown TRANSPOSÉ : 1 ligne = 1 critère, 1 colonne = 1 groupe.
    La recommandation de l'IA vient EN TÊTE (page 1 du PDF avec `saut_de_page`, 02/11/2026).
    """
    noms = [g.get("nom", "?") for g in groupes_data]
    lignes: list[str] = []
    if titre:
        lignes += [f"# {titre}", ""]
    if recommandation:
        lignes += [recommandation_markdown(recommandation, saut_de_page=saut_de_page), "",
                   "## Tableau comparatif détaillé", ""]

    lignes.append("| Critère | " + " | ".join(_md_cell(n) for n in noms) + " |")
    lignes.append("|" + "---|" * (len(noms) + 1))
    for col in colonnes:
        cellules = [_md_cell(g.get("valeurs", {}).get(col, "N/A")) for g in groupes_data]
        lignes.append(f"| **{_md_cell(col)}** | " + " | ".join(cellules) + " |")

    if classement:
        lignes += ["", classement_markdown(classement)]

    fiches = fiches_markdown(groupes_data)
    if fiches:
        lignes += ["", fiches]

    if synthese:
        lignes += ["", "## Synthèse des écarts", "", synthese.strip()]

    return "\n".join(lignes)


def _generer_xlsx(
    template_path: Path | None,
    groupes_data: list[dict],
    colonnes: list[str],
    synthese: str | None,
    classement: dict | None = None,
) -> bytes:
    """
    Rendu tableur : 1 ligne par groupe, 1 colonne par critère.
    Avec template → on remplit le fichier fourni (sa mise en forme est conservée).
    Sans template → feuille créée de zéro, avec une 1ʳᵉ colonne « Candidat / Société ».
    """
    import openpyxl
    from openpyxl.styles import Alignment, Font

    if template_path and template_path.exists():
        wb = openpyxl.load_workbook(str(template_path))
        ws = wb.active
        decalage = 0            # le template porte déjà ses propres colonnes
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Comparatif"
        decalage = 1            # 1ʳᵉ colonne réservée au nom du groupe
        for col_idx, entete in enumerate(["Candidat / Société"] + colonnes, start=1):
            cellule = ws.cell(row=1, column=col_idx, value=entete)
            cellule.font = Font(bold=True)
            cellule.alignment = Alignment(vertical="top", wrap_text=True)
            ws.column_dimensions[cellule.column_letter].width = 26 if col_idx == 1 else 22
        ws.freeze_panes = "B2"

    for row_idx, groupe in enumerate(groupes_data, start=2):
        if decalage:
            ws.cell(row=row_idx, column=1, value=groupe.get("nom", "")).font = Font(bold=True)
        for col_idx, colonne in enumerate(colonnes, start=1 + decalage):
            valeur = groupe.get("valeurs", {}).get(colonne, "N/A")
            cellule = ws.cell(row=row_idx, column=col_idx, value=valeur)
            cellule.alignment = Alignment(vertical="top", wrap_text=True)

    if synthese:
        depart = len(groupes_data) + 4
        titre = ws.cell(row=depart, column=1, value="Synthèse des écarts")
        titre.font = Font(bold=True)
        for i, ligne in enumerate(synthese.strip().split("\n"), start=depart + 1):
            if ligne.strip():
                ws.cell(row=i, column=1, value=ligne.strip())

    ajouter_feuille_classement(wb, classement)
    ajouter_feuille_fiches(wb, groupes_data)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _generer_docx(
    colonnes: list[str],
    groupes_data: list[dict],
    synthese: str | None,
    titre: str,
    classement: dict | None = None,
    recommandation: dict | None = None,
) -> bytes:
    """Rendu Word : un VRAI tableau Word (transposé) — pas du Markdown en texte brut."""
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_heading(titre, level=0)
    if recommandation:
        # Page 1 = le candidat recommandé (02/11/2026) ; le tableau suit, après un saut de page.
        ajouter_recommandation_docx(doc, recommandation)
        doc.add_heading("Tableau comparatif détaillé", level=1)

    noms = [g.get("nom", "?") for g in groupes_data]
    table = doc.add_table(rows=1, cols=len(noms) + 1)
    table.style = "Table Grid"

    entete = table.rows[0].cells
    entete[0].text = "Critère"
    for i, nom in enumerate(noms, start=1):
        entete[i].text = str(nom)
    for cellule in entete:
        for paragraphe in cellule.paragraphs:
            for run in paragraphe.runs:
                run.bold = True

    for col in colonnes:
        cellules = table.add_row().cells
        cellules[0].text = str(col)
        for paragraphe in cellules[0].paragraphs:
            for run in paragraphe.runs:
                run.bold = True
        for i, groupe in enumerate(groupes_data, start=1):
            cellules[i].text = str(groupe.get("valeurs", {}).get(col, "N/A"))

    if classement:
        doc.add_heading("Classement provisoire", level=1)
        t = doc.add_table(rows=1, cols=4)
        t.style = "Table Grid"
        for cellule, texte in zip(t.rows[0].cells, ("Rang", "Candidat", "Total", "%")):
            cellule.text = texte
        for l in classement["lignes"]:
            ligne = t.add_row().cells
            ligne[0].text = str(l["rang"])
            ligne[1].text = l["nom"] + (f" (⚠ {l['notes_manquantes']} note(s) manquante(s))" if l["incomplet"] else "")
            ligne[2].text = f"{l['total']:g} / {l['max']:g}"
            ligne[3].text = f"{l['pct']:g} %"
        doc.add_paragraph("Calculé par Matothèque à partir des notes proposées par l'IA — à valider par la commission.")

    ajouter_fiches_docx(doc, groupes_data)

    if synthese:
        doc.add_heading("Synthèse des écarts", level=1)
        for ligne in synthese.strip().split("\n"):
            texte = ligne.strip()
            if not texte:
                continue
            if texte.startswith(("- ", "* ")):
                doc.add_paragraph(texte[2:].strip(), style="List Bullet")
            else:
                doc.add_paragraph(texte)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _xlsx_avec_recommandation(contenu: bytes, reco: dict | None) -> bytes:
    """Ajoute la feuille « Recommandation » en tête d'un classeur déjà rendu (tableau ou grille)."""
    if not reco:
        return contenu
    import openpyxl
    wb = openpyxl.load_workbook(BytesIO(contenu))
    ajouter_feuille_recommandation(wb, reco)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _generer_pdf(contenu_md: str, titre: str) -> bytes:
    """
    Rendu PDF : le MÊME que l'export des rapports (`services.export_service.rendre_pdf`).
    Avant le 11/10/2026, ce module importait `_html_document` depuis `routers.export`, d'où elle
    avait été déplacée : l'ImportError était rapportée « Dépendance manquante pour l'export pdf ».
    """
    from services.export_service import rendre_pdf
    return rendre_pdf(contenu_md, titre, paysage=True)   # une colonne par candidat : paysage


# ─── Tâche de fond ───────────────────────────────────────────────────────────


# Le calcul lui-même (critères → groupes → synthèse) est le handler `comparatif` du worker
# durable : services/compare_jobs.py.


# ─── Endpoints ───────────────────────────────────────────────────────────────


@router.post("/generate/compare/criteres")
async def proposer_criteres(request: CriteresRequest):
    """
    Propose des critères de comparaison à partir d'un échantillon de documents.
    Sert l'option « l'IA propose » de l'étape « Critères de comparaison » : la liste
    renvoyée est **éditable** côté UI avant lancement.
    """
    from services import runtime_config

    # Résolution unique : « Auto » = usage rapport (ou modèle GECO en mode GECO), explicite = installé ou GECO confirmé.
    resolu = await modeles_externes.resoudre_modele_interactif(request.model, "rapport")
    docs = await _charger_documents(request.document_ids[:6])
    if not docs:
        raise HTTPException(status_code=404, detail="Aucun document exploitable")

    model = resolu.nom
    with resolu.sortie("/api/generate/compare/criteres"):   # ouvre l'envoi GECO (liste blanche) si modèle GECO
        colonnes, par_defaut = await _deduire_colonnes(docs, request.instructions, model, OllamaService())
    log.info("Critères proposés", nb_docs=len(docs), colonnes=colonnes, par_defaut=par_defaut)
    return {"colonnes": colonnes, "model": model, "par_defaut": par_defaut}


@router.post("/generate/compare", status_code=202)
async def start_compare(
    request: CompareRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Lance la génération du tableau comparatif en arrière-plan.

    `template_id` et `colonnes` sont tous deux FACULTATIFS : sans l'un ni l'autre,
    les critères sont déduits des documents par l'IA au début du traitement.
    """
    resolu = await modeles_externes.resoudre_modele_interactif(request.model, "rapport")
    template_path: Path | None = None
    colonnes: list[str] = []
    grille_dict: dict | None = None
    criteres_en_lignes = False
    criteres_ignores = 0

    if request.template_id:
        try:
            template_uuid = uuid.UUID(request.template_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="template_id invalide")

        result = await db.execute(select(Template).where(Template.id == template_uuid))
        template = result.scalar_one_or_none()
        if not template:
            raise HTTPException(status_code=404, detail="Template non trouvé")

        template_path = Path(template.chemin_fichier)
        if not template_path.exists():
            raise HTTPException(status_code=404, detail="Fichier template introuvable sur le disque")

        # Grille d'analyse (critères en LIGNES, un bloc « Avis / Note » par candidat) : les
        # critères sont ses lignes, et le .xlsx rendu sera la grille elle-même, remplie.
        from services.grille_analyse import appliquer_correction, detecter_grille
        grille = detecter_grille(template_path)
        if grille is None:
            # Forme apprise par l'IA locale (aperçu du modèle) : reconnue sans nouvel appel à l'IA.
            from services import grille_apprise
            grille = grille_apprise.reconnaitre(template_path, await grille_apprise.charger(db))
        if grille and request.grille_correction:
            try:
                grille = appliquer_correction(grille, request.grille_correction.model_dump(exclude_unset=True))
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        if grille:
            if len(request.groupes) > len(grille.blocs):
                raise HTTPException(
                    status_code=400,
                    detail=f"La grille prévoit {len(grille.blocs)} candidat(s), "
                           f"{len(request.groupes)} groupe(s) fourni(s)",
                )
            # Grille aux noms déjà saisis : chaque candidat doit trouver SA colonne, sinon on le dit
            # AVANT l'analyse (renommer le candidat suffit) plutôt que de remplir la grille à moitié.
            from services.grille_analyse import blocs_pour_groupes
            places = blocs_pour_groupes(grille, [{"nom": g.nom} for g in request.groupes])
            sans_colonne = [g.nom for g, b in zip(request.groupes, places) if b is None]
            if sans_colonne:
                noms_grille = ", ".join(f"« {b.nom} »" for b in grille.blocs if b.nom)
                raise HTTPException(
                    status_code=400,
                    detail=f"Candidat(s) introuvable(s) dans la grille : {', '.join(f'« {n} »' for n in sans_colonne)}. "
                           f"Noms de la grille : {noms_grille}. Renommez le candidat comme dans la grille "
                           "(un nom contenu dans l'autre suffit), puis relancez.",
                )
            grille_dict = grille.to_dict()
            colonnes = [c.titre for c in grille.criteres]
            # Copie PROPRE à cette analyse : le modèle peut être supprimé ou renvoyé pendant
            # qu'elle tourne (01/10/2026 — le .xlsx rendu était alors un tableau générique).
            import shutil
            copies = Path(settings.storage_templates) / "_analyses"
            copies.mkdir(parents=True, exist_ok=True)
            copie = copies / f"{uuid.uuid4().hex}.xlsx"
            shutil.copyfile(template_path, copie)
            grille_dict["fichier"] = str(copie)
        else:
            # Liste de critères EN LIGNES sans bloc par candidat (en-tête « Critère », « Libellé »…
            # n'importe où dans les premières lignes) : ce sont eux les critères, et le .xlsx rendu
            # sera un tableau neuf — écrire dans la grille l'abîmerait. Sinon : ligne 1, comme avant.
            from services.grille_analyse import lire_liste_criteres
            liste = lire_liste_criteres(template_path)
            if liste:
                tous = _nettoyer_colonnes_sans_plafond([c.colonne for c in liste])
                colonnes = tous[:MAX_COLONNES]
                criteres_ignores = len(tous) - len(colonnes)
                criteres_en_lignes = True
            else:
                colonnes = _lire_colonnes_template(template_path)
        if not colonnes:
            raise HTTPException(
                status_code=400,
                detail="Grille Excel non reconnue : ni bloc « Avis / Note » par candidat, ni colonne "
                       "« Critère » / « Libellé », ni en-têtes en ligne 1 (un titre seul n'en est pas). "
                       "Choisissez « L'IA propose » ou « Je les saisis » pour les critères.",
            )

    elif request.colonnes:
        colonnes = _nettoyer_colonnes(request.colonnes)
        if not colonnes:
            raise HTTPException(status_code=400, detail="Aucun critère de comparaison valide")

    model = resolu.nom   # « Auto » → usage rapport ; sinon le modèle résolu (MATO installé, ou GECO confirmé)

    # Tâche DURABLE : exécutée par le worker (services/compare_jobs.py), état en base → survit à un
    # redémarrage et reste lisible quel que soit le process uvicorn qui sert le suivi ensuite.
    from services import job_worker
    job_id = await job_worker.enqueue(db, "comparatif", {
        "groupes": [{"nom": g.nom, "document_ids": g.document_ids} for g in request.groupes],
        "template_id": request.template_id,
        "model": model,
        "colonnes": colonnes,
        "criteres_auto": not colonnes,
        "instructions": request.instructions,
        "synthese": request.synthese,
        "fiches": request.fiches,
        "documents_marche": [d for d in request.documents_marche if _valid_uuid(d)],
        "grille": grille_dict,
        "criteres_en_lignes": criteres_en_lignes,
        "criteres_ignores": criteres_ignores,
        **modeles_externes.marque_origine(resolu),   # recontrôlée par le worker avant l'envoi
    })
    await db.commit()

    log.info(
        "Comparaison lancée",
        job_id=job_id, nb_groupes=len(request.groupes),
        colonnes=colonnes, criteres_auto=not colonnes,
    )
    return {
        "job_id": job_id,
        "statut": "en_attente",
        "nb_groupes": len(request.groupes),
        "colonnes": colonnes,
        "criteres_auto": not colonnes,
        "stream_url": f"/api/generate/compare/stream/{job_id}",
    }


@router.get("/generate/compare/stream/{job_id}")
async def stream_compare(job_id: str):
    """
    Flux SSE de progression de la comparaison.

    Événements émis :
      {"statut": "criteres", "message": "…"} puis {"statut": "criteres", "colonnes": [...]}
      {"groupe": "Société A", "statut": "running", "index": 1, "total": 3}
      {"groupe": "Société A", "statut": "done",    "index": 1, "total": 3}
      {"statut": "synthese", "message": "…"}
      {"statut": "complete", "colonnes": [...], "resultat_url": "…", "download_url": "…"}
      {"statut": "failed",   "erreur": "..."}
    """
    if not _valid_uuid(job_id):
        raise HTTPException(status_code=400, detail="ID invalide")

    def _sse(evt: dict) -> str:
        return f"data: {json.dumps(evt)}\n\n"

    async def event_generator():
        """
        Relit l'état EN BASE à chaque tour : n'importe quel process uvicorn peut servir ce flux.
        Un commentaire SSE part toutes les ~15 s pendant l'attente : sans lui, le proxy nginx
        coupe un flux muet au bout de 60 s alors que la tâche attend son tour dans la file GPU.
        """
        from database import AsyncSessionLocal

        position = 0
        attente, max_attente = 0.0, 3600.0   # la file GPU peut être longue (lots d'analyse d'images)
        depuis_signal = 0.0
        attente_annoncee: str | None = None

        while attente < max_attente:
            async with AsyncSessionLocal() as db:
                job = await db.get(Job, uuid.UUID(job_id))
                if job is None or job.type != "comparatif":
                    yield _sse({"statut": "failed", "erreur": "Job introuvable"})
                    return
                statut, erreur = job.statut, job.erreur
                resultat = dict(job.resultat or {})
                drapeau = await db.get(Config, "ia_pause") if statut == "pending" else None
                pause = runtime_config.est_actif(drapeau.valeur if drapeau else None)

            # Le motif de l'attente est relu EN BASE à chaque tour (pas le cache du process, figé
            # pendant un long flux) : on l'annonce, et on le réannonce s'il change (pause levée).
            if statut == "pending":
                message = message_attente(pause)
                if message != attente_annoncee:
                    yield _sse({"statut": "criteres", "message": message})
                    attente_annoncee = message

            events = resultat.get("events") or []
            while position < len(events):
                yield _sse(events[position])
                position += 1
                depuis_signal = 0.0

            if statut == "completed":
                yield _sse({
                    "statut": "complete",
                    "colonnes": resultat.get("colonnes") or [],
                    "resultat_url": f"/api/generate/compare/resultat/{job_id}",
                    "download_url": f"/api/generate/compare/download/{job_id}",
                })
                return
            if statut in ("failed", "cancelled"):
                yield _sse({"statut": "failed",
                            "erreur": erreur or ("Comparaison annulée" if statut == "cancelled" else "Comparaison en échec")})
                return

            await asyncio.sleep(1.0)
            attente += 1.0
            depuis_signal += 1.0
            if depuis_signal >= 15:
                yield ": attente\n\n"   # commentaire SSE : garde la connexion ouverte, ignoré par EventSource
                depuis_signal = 0.0

        yield _sse({"statut": "failed", "erreur": "Délai dépassé — la comparaison continue, rouvrez-la plus tard"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _charger_etat(job_id: str, db: AsyncSession) -> dict:
    """État d'une comparaison terminée, lu en base (`jobs.resultat`) — identique sur tout process."""
    if not _valid_uuid(job_id):
        raise HTTPException(status_code=400, detail="ID invalide")

    result = await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job introuvable")
    if job.statut == "failed":
        raise HTTPException(status_code=400, detail=job.erreur or "Comparaison en échec")
    if job.statut != "completed" or not job.resultat:
        raise HTTPException(status_code=400, detail="La comparaison n'est pas encore terminée")

    return {
        "colonnes": job.resultat.get("colonnes", []),
        "groupes": job.resultat.get("groupes", []),
        "synthese": job.resultat.get("synthese"),
        "criteres_par_defaut": job.resultat.get("criteres_par_defaut", False),
        "groupes_en_echec": job.resultat.get("groupes_en_echec", []),
        "template_id": (job.parametres or {}).get("template_id"),
        "grille": (job.parametres or {}).get("grille"),
        "criteres_en_lignes": (job.parametres or {}).get("criteres_en_lignes", False),
        "recommandation": job.resultat.get("recommandation"),
        "rev": int(job.resultat.get("rev") or 0),   # +1 à chaque réparation : invalide le cache des exports
    }


@router.get("/generate/compare/resultat/{job_id}")
async def resultat_compare(job_id: str, db: AsyncSession = Depends(get_db)):
    """Tableau extrait : colonnes, valeurs par groupe, synthèse et rendu Markdown prêt à afficher."""
    etat = await _charger_etat(job_id, db)
    colonnes = etat.get("colonnes") or []
    groupes = etat.get("groupes") or []
    # Total pondéré + classement : calculés ici, par le code (services/classement.py).
    classement = calculer_classement(groupes, colonnes, etat.get("grille"))
    return {
        "job_id": job_id,
        "colonnes": colonnes,
        "groupes": groupes,
        "synthese": etat.get("synthese"),
        "markdown": _construire_markdown(colonnes, groupes, etat.get("synthese"), classement=classement,
                                         recommandation=etat.get("recommandation")),
        "classement": classement,
        "recommandation": etat.get("recommandation"),
        "formats": list(FORMATS),
        "criteres_par_defaut": etat.get("criteres_par_defaut", False),
        "groupes_en_echec": etat.get("groupes_en_echec", []),
    }


async def _template_path_pour(etat: dict, db: AsyncSession) -> Path | None:
    """Retrouve le fichier template d'un job (s'il en avait un) pour régénérer le .xlsx."""
    template_id = etat.get("template_id")
    if not template_id or not _valid_uuid(template_id):
        return None
    result = await db.execute(select(Template).where(Template.id == uuid.UUID(template_id)))
    template = result.scalar_one_or_none()
    if not template:
        return None
    chemin = Path(template.chemin_fichier)
    return chemin if chemin.exists() else None


@router.post("/generate/compare/reparer/{job_id}", status_code=202)
async def reparer_compare(job_id: str, db: AsyncSession = Depends(get_db)):
    """
    Répare une comparaison terminée SANS tout relancer : notes récupérées, critères en échec
    réévalués, fiches manquantes rédigées (services/compare_jobs.handler_comparatif_reparer).
    """
    await _charger_etat(job_id, db)   # 400/404 explicites si pas terminée / introuvable
    from services import job_worker
    reparation = await job_worker.enqueue(db, "comparatif_reparer", {"job_id": job_id})
    await db.commit()
    log.info("Réparation du comparatif demandée", job_id=job_id, reparation=reparation)
    return {"job_id": reparation}


@router.get("/generate/compare/download/{job_id}")
async def download_compare(
    job_id: str,
    format: str = Query(default="xlsx", description="xlsx | pdf | docx | md"),
    db: AsyncSession = Depends(get_db),
):
    """
    Télécharge le tableau comparatif dans le format demandé.
    Les valeurs sont déjà extraites : changer de format ne relance JAMAIS l'IA.
    """
    fmt = (format or "xlsx").lower().strip()
    if fmt not in FORMATS:
        raise HTTPException(status_code=400, detail=f"Format inconnu : {fmt} (attendu : {', '.join(FORMATS)})")

    etat = await _charger_etat(job_id, db)
    colonnes = etat.get("colonnes") or []
    groupes = etat.get("groupes") or []
    if not colonnes or not groupes:
        raise HTTPException(status_code=500, detail="Tableau vide — rien à exporter")

    synthese = etat.get("synthese")
    reco = etat.get("recommandation")
    classement = calculer_classement(groupes, colonnes, etat.get("grille"))
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    titre = "Tableau comparatif"

    cle = (job_id, fmt, etat.get("rev", 0))
    if cle in _rendus:
        _rendus.move_to_end(cle)
    else:
        try:
            if fmt == "md":
                contenu = _construire_markdown(colonnes, groupes, synthese, titre, classement=classement,
                                               recommandation=reco).encode("utf-8")
            elif fmt == "xlsx":
                # Critères lus EN LIGNES dans une grille sans bloc candidat : tableau neuf (écrire
                # un candidat par ligne dans cette grille en écraserait les critères).
                template_path = None if etat.get("criteres_en_lignes") else await _template_path_pour(etat, db)
                grille_fichier = Path((etat.get("grille") or {}).get("fichier") or "")
                if etat.get("grille") and grille_fichier.is_file():
                    template_path = grille_fichier
                if etat.get("grille") and template_path:
                    # Grille d'analyse : on rend LE classeur fourni, rempli bloc par bloc.
                    from services.grille_analyse import Grille, remplir_grille
                    contenu = remplir_grille(template_path, Grille.from_dict(etat["grille"]), groupes, classement)
                else:
                    contenu = _generer_xlsx(template_path, groupes, colonnes, synthese, classement=classement)
                contenu = _xlsx_avec_recommandation(contenu, reco)   # 1re feuille, grille comprise
            elif fmt == "docx":
                contenu = _generer_docx(colonnes, groupes, synthese, titre, classement=classement,
                                        recommandation=reco)
            else:  # pdf
                contenu_md = _construire_markdown(colonnes, groupes, synthese, titre=None, classement=classement,
                                                  recommandation=reco, saut_de_page=True)
                contenu = _generer_pdf(contenu_md, titre)
            _rendus[cle] = contenu
            while len(_rendus) > _RENDUS_MAX:   # borné : l'ancien cache grossissait sans fin
                _rendus.popitem(last=False)
        except ImportError as e:
            log.error("Dépendance manquante pour l'export", format=fmt, erreur=str(e))
            raise HTTPException(status_code=500, detail=f"Dépendance manquante pour l'export {fmt} : {e}")
        except Exception as e:
            log.error("Erreur export comparatif", format=fmt, erreur=str(e), type_err=type(e).__name__)
            raise HTTPException(status_code=500, detail=f"Erreur export {fmt} : {e}")

    media_types = {
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
        "md": "text/markdown; charset=utf-8",
    }

    from routers.export import _fichier_reponse
    return _fichier_reponse(_rendus[cle], f"comparatif_{horodatage}.{fmt}", media_types[fmt])
