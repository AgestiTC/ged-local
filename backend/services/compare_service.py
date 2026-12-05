"""
Service du tableau comparatif — plan cohérence-structure, étape 11, lot D
=========================================================================
Appels IA (critères, analyse d'un groupe, synthèse des écarts), préparation du contexte et rendus
(xlsx · pdf · docx · md), déplacés tels quels de `routers/compare.py` : le worker (`compare_jobs`)
n'a plus à importer un routeur. Les noms privés sont CONSERVÉS (références de tests et d'outils).
"""
import json
import re
import uuid
from io import BytesIO
from pathlib import Path

from sqlalchemy import select

from logger import get_logger
from models.document import Document
from services import cause_echec_ia, prompts, runtime_config
from services.classement import ajouter_feuille_classement, classement_markdown
from services.fiches_candidats import ajouter_feuille_fiches, ajouter_fiches_docx, fiches_markdown
from services.ollama_service import ErreurGeco, OllamaService, avec_usage  # usage IA déclaré (prompts A3b)
from services.recommandation_comparatif import (
    ajouter_feuille_recommandation, ajouter_recommandation_docx, recommandation_markdown,
)
from utils.contexte_ia import assembler_documents

log = get_logger(__name__)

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
