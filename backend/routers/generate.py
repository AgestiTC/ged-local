"""
Router Generate — /api/generate
================================
Génération de rapports à partir de documents sélectionnés.

Endpoints :
  POST /generate/report           → génère un rapport (streaming SSE)
  POST /generate/fill-template    → remplit un template DOCX
  GET  /generate/stream/{job_id}  → flux SSE d'un rapport en cours
  GET  /generate/status/{job_id}  → statut d'un job de génération

Le streaming SSE permet l'affichage progressif côté frontend.
"""

import asyncio
import json
import re
import uuid
from typing import Literal, NamedTuple
from urllib.parse import quote

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from models.document import Document
from models.job import Job
from services import audit, journal_questions, modeles_externes, prompts, runtime_config
from services.ollama_service import ErreurGeco, OllamaService
from utils.contexte_ia import assembler_documents

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()

# Le rapport en cours vit EN BASE (`jobs.resultat["rapport"]`), écrit par le worker durable
# (services/rapport_jobs.py). Avant (18/09/2026) : un dict par process uvicorn — avec `--workers 2`,
# le flux servi par l'autre process ne voyait rien et rendait un rapport vide.


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    """
    Dialogue LIBRE avec l'IA.

    `ged_mode` pilote l'appui sur la GED (RAG) :
      - "auto"     : (défaut) la GED n'est interrogée que si la question porte sur les documents
                     de l'utilisateur (pré-détection sans LLM, puis `qa_service.comprendre`) ;
      - "toujours" : récupération systématique ;
      - "jamais"   : aucun appel à `qa_service`.
    `use_ged` est conservé pour les anciens clients : True → "toujours" ; False EXPLICITE →
    "jamais" (ces clients, ex. le chat « IA Internet », disaient non à la GED : on ne leur
    ouvre pas les documents par surprise) ; absent → "auto". `ged_mode` l'emporte s'il est fourni.
    """
    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None   # None/'' → modèle par défaut des Paramètres
    use_ged: bool | None = None
    ged_mode: Literal["auto", "toujours", "jamais"] | None = None
    #: Clé du registre des prompts (A6) : son texte actif est placé en PREMIER message système,
    #: avant l'historique — aucun texte de consigne ne transite par le navigateur. Seules les clés
    #: de `CONSIGNES_CHAT` sont admises (422 sinon).
    consigne_systeme: str | None = None


#: Consignes système qu'un client du chat peut demander par leur clé (A6).
CONSIGNES_CHAT = frozenset({"internet.formulation"})


def _mode_ged(body: ChatRequest) -> str:
    """Mode GED effectif (voir `ChatRequest`)."""
    if body.ged_mode:
        return body.ged_mode
    if body.use_ged is True:
        return "toujours"
    if body.use_ged is False:
        return "jamais"
    return "auto"


# Vocabulaire de pièces / données personnelles : signal « la question porte sur mes documents ».
_MOTS_PIECES = (
    "licence", "attestation", "contrat", "facture", "bulletin", "fiche de paie", "fiche de paye",
    "numero", "numéro", "document", "documents", "dossier", "passeport", "carte d'identite",
    "carte d'identité", "diplome", "diplôme", "devis", "avenant", "releve", "relevé", "justificatif",
    "quittance", "assurance", "mutuelle", "impot", "impôt", "avis d'imposition", "certificat",
    "ordonnance", "cv", "scan",
)
_RE_POSSESSIF = re.compile(r"\b(mon|ma|mes)\b", re.IGNORECASE)
_RE_PIECES = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(m) for m in _MOTS_PIECES) + r")(?!\w)")


def _question_peut_etre_documentaire(question: str) -> bool:
    """
    Pré-détection BON MARCHÉ (sans LLM) : la question vise-t-elle peut-être les documents de
    l'utilisateur ? Vrai si possessif (mon/ma/mes), vocabulaire de pièces, ou nom propre
    (mot capitalisé hors début de phrase). Les faux positifs sont acceptés : `comprendre` tranche
    ensuite. Les faux négatifs restent rattrapables par le mode « toujours ».
    """
    q = (question or "").strip()
    if not q:
        return False
    bas = q.lower()
    if _RE_POSSESSIF.search(bas) or _RE_PIECES.search(bas):
        return True
    # Nom propre : mot capitalisé qui n'ouvre pas une phrase.
    debut = True
    for m in re.finditer(r"\S+", q):
        mot = m.group(0)
        mot_nu = mot.strip("\"'«»()[]{}.,;:!?…")
        if not debut and len(mot_nu) > 1 and mot_nu[:1].isupper() and not mot_nu.isupper():
            return True
        debut = mot[-1:] in ".!?:…"
    return False


def _intent_documentaire(intent: dict) -> bool:
    """L'intention extraite par `qa_service.comprendre` vise-t-elle des documents ?"""
    return bool(intent.get("personnes") or intent.get("organisations") or intent.get("type_piece")
                or (intent.get("intent") or "autre") != "autre")


# Consignes système du chat (RAG). Deux cas, l'intention générale n'en reçoit AUCUNE.
# Textes : registre `services/prompts.py`, clés « chat.ged.extraits » et « chat.ged.vide ».


class ContexteGed(NamedTuple):
    """Résultat de `_contexte_ged` : texte à injecter + documents cités ({id, nom})."""
    contexte: str
    sources: list[dict]
    documentaire: bool = False   # l'intention visait des documents (même si aucun extrait n'a été trouvé)


_AUCUN_CONTEXTE = ContexteGed("", [])
_NB_SOURCES_ENTETE = 5
_NOM_SOURCE_MAX = 80
_ENTETE_SOURCES_MAX = 3000       # taille MAX de la valeur ENCODÉE (les proxys coupent vers 8 Ko)
_QUESTION_MAX = 500              # question transmise à `comprendre`


_FICHE_MAX = 4000   # caractères d'une réponse validée donnés à l'IA (une correction peut aller à 20 000)


def _date_fr(iso: str | None) -> str:
    """« 2026-11-20T… » → « 20/11/2026 » (vide si illisible)."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else ""


def _entete_fiche(fiche: dict) -> str:
    """`X-Rag-Fiche` (B5) : JSON {question_id, date, corrigee, sources[noms]} percent-encodé, comme X-Ged-Sources."""
    noms = [str(s.get("nom") or "")[:_NOM_SOURCE_MAX] for s in fiche["sources"][:_NB_SOURCES_ENTETE]]
    valeur = {"question_id": fiche["question_id"], "date": fiche["date"], "corrigee": fiche["corrigee"],
              "sources": noms}
    texte = quote(json.dumps(valeur, ensure_ascii=False), safe="")
    while noms and len(texte) > _ENTETE_SOURCES_MAX:
        noms.pop()
        texte = quote(json.dumps(valeur, ensure_ascii=False), safe="")
    return texte


def _entetes_ged(ctx: ContexteGed) -> dict[str, str]:
    """
    En-têtes de réponse destinés au front. Un en-tête HTTP est ASCII : `X-Ged-Sources` =
    JSON `[{"id","nom"}, …]` puis percent-encoding (`urllib.parse.quote`, safe=""), à décoder
    côté client par `decodeURIComponent` + `JSON.parse`. Noms tronqués, liste bornée.
    """
    sources = [{"id": s.get("id"), "nom": str(s.get("nom", ""))[:_NOM_SOURCE_MAX]}
               for s in ctx.sources[:_NB_SOURCES_ENTETE]] if ctx.contexte else []
    valeur = quote(json.dumps(sources, ensure_ascii=False), safe="")
    while sources and len(valeur) > _ENTETE_SOURCES_MAX:   # CJK/accents : x9 à l'encodage
        sources.pop()
        valeur = quote(json.dumps(sources, ensure_ascii=False), safe="")
    return {"X-Ged-Utilise": "1" if ctx.contexte else "0", "X-Ged-Sources": valeur}


# Mots d'une QUESTION (interrogation, politesse, verbes de demande) à retirer pour en faire une
# requête de recherche, en plus des mots vides de `pertinence`. « Quel est la licence d'athlétisme
# de Thomas ? » → « licence athlétisme thomas », la requête qui trouve l'attestation dans la GED.
_MOTS_QUESTION = frozenset("""
    quel quelle quels quelles quoi comment combien où quand pourquoi qu ce cela ça
    peux peut pouvez pourrais pourriez donne donner donnez dis dire dites trouve trouver trouvez
    cherche chercher montre montrer montrez connais connaître sais savoir rappelle rappeler
    svp stp merci bonjour il ils elles y
""".split())
_REQUETE_MAX = 200


def _requete_mots_cles(question: str) -> str:
    """Question → requête de mots-clés (ordre conservé, sans doublon, bornée). Fonction pure."""
    from services.pertinence import _MOTS_VIDES

    mots = re.findall(r"\w+", (question or "").lower())
    utiles = [m for m in mots if len(m) > 1 and m not in _MOTS_VIDES and m not in _MOTS_QUESTION]
    return " ".join(dict.fromkeys(utiles))[:_REQUETE_MAX].strip()


async def _recherche_mots_cles(question: str, nb: int) -> list[dict]:
    """
    La recherche de la page GED, lancée avec les mots-clés de la question : ne garde que les
    documents que le gate juge PERTINENTS (même règle qu'à l'écran). Renvoie des dicts au format
    des candidats de `qa_service` ({id, nom, texte, meta_texte}). Un échec → [] : le repli sur
    les signaux de `qa_service` prend le relais.
    """
    from database import AsyncSessionLocal
    from routers.search import search

    requete = _requete_mots_cles(question)
    if not requete:
        return []
    try:
        async with AsyncSessionLocal() as db:
            rep = await search(q=requete, type="hybrid", limit=nb, offset=0, categorie=None,
                               extension=None, inclure_non_pertinents=False, question=question,
                               sans_docs_wiki=True, db=db)
            pertinents = [r for r in rep.get("resultats", []) if r.get("pertinent")][:nb]
            if not pertinents:
                return []
            ids = [uuid.UUID(r["id"]) for r in pertinents]
            textes = {str(d.id): d.texte_extrait or "" for d in
                      (await db.execute(select(Document).where(Document.id.in_(ids)))).scalars()}
    except Exception as e:  # noqa: BLE001 — un échec de recherche ne doit pas casser le chat
        log.warning("Chat GED — recherche par mots-clés indisponible", erreur=str(e))
        return []

    candidats = []
    for r in pertinents:
        meta = r.get("metadonnees_ia") or {}
        meta_texte = " ".join(filter(None, [meta.get("resume"), " ".join(meta.get("tags") or [])]))
        candidats.append({"id": r["id"], "nom": r["nom"], "texte": textes.get(r["id"], ""),
                          "meta_texte": meta_texte})
    return candidats


async def _contexte_ged(question: str, nb: int = 5, taille: int = 1500, auto: bool = False) -> ContexteGed:
    """
    Récupère des extraits de documents pertinents pour nourrir le chat (RAG).

    ⚠️ On NE cherche PAS la question brute (« peux-tu citer 3 entreprises où Thomas a travaillé ? »)
    — le full-text exige tous les mots → 0 résultat, et le gate rejette les formulations en question.
    On réutilise la **compréhension Q&R** (`qa_service`) : extraction des signaux (personnes,
    organisations, type de pièce) → récupération ciblée → extraits (texte, ou métadonnées si image).

    `auto=True` : si `comprendre` ne voit aucun signal documentaire, on ne récupère rien.
    """
    from database import AsyncSessionLocal
    from services import qa_service, runtime_config

    model = runtime_config.model_for("chat")
    try:
        intent = await qa_service.comprendre(question[:_QUESTION_MAX], model)
        documentaire = _intent_documentaire(intent)
        if auto and not documentaire:
            log.info("Chat GED auto — intention non documentaire", nb_chars_question=len(question))
            return _AUCUN_CONTEXTE
        # 1) Les MOTS de la question, par la recherche de la page GED (gate de pertinence) : c'est
        #    elle qui trouve « l'attestation de licence ». 2) À défaut, les signaux de qa_service
        #    (personne + type de pièce) — qui, seuls, ramenaient des fiches de paie (09/11/2026).
        candidats = await _recherche_mots_cles(question[:_QUESTION_MAX], nb)
        if not candidats:
            async with AsyncSessionLocal() as db:
                candidats = await qa_service.recuperer(intent, db)
    except Exception as e:  # noqa: BLE001 — un échec de récupération ne doit pas casser le chat
        log.warning("Contexte GED indisponible", erreur=str(e))
        return _AUCUN_CONTEXTE

    # Document long : le passage indexé le plus proche de la question plutôt que son début (plan
    # RAG, B1). Sans vecteurs ni Ollama, `meilleurs_passages` rend {} → le début, comme avant.
    from services import passages as passages_proches
    longs = [c.get("id") for c in candidats[:nb] if len((c.get("texte") or "").strip()) > taille and c.get("id")]
    proches = await passages_proches.meilleurs_passages(question[:_QUESTION_MAX], longs) if longs else {}

    blocs, sources = [], []
    for c in candidats[:nb]:
        # Texte extrait, ou à défaut le résumé/tags/entités (utile pour une image sans OCR).
        brut = (c.get("texte") or "").strip() or (c.get("meta_texte") or "").strip()
        extrait = passages_proches.extrait_pour(brut, proches.get(str(c.get("id"))), taille)
        if extrait:
            blocs.append(f"--- Document : {c['nom']} ---\n{extrait}")
            # `passages` : morceaux indexés réellement envoyés (journal des questions, B2) ; [] = début
            # du texte ou texte entier. Les en-têtes de réponse n'en lisent que id et nom.
            envoyes = [i for i, _ in sorted(proches.get(str(c.get("id"))) or [])] if extrait.startswith("[…]") else []
            sources.append({"id": c.get("id"), "nom": c["nom"], "passages": envoyes})
    contexte = "\n\n".join(blocs)
    # Journal sans la question ni les noms de documents (confidentialité) : compteurs seulement.
    log.info("Chat GED — contexte construit", intent=intent.get("intent"),
             nb_candidats=len(candidats), nb_extraits=len(sources), nb_chars=len(contexte))
    return ContexteGed(contexte, sources, documentaire)


class CourrierChamps(BaseModel):
    """Tuile « Courrier / mail » de Créer (25/11/2026) : la demande reste dans `prompt`."""
    genre: Literal["courrier", "mail"] = "courrier"
    destinataire: str = Field(default="", max_length=500)
    objet: str = Field(default="", max_length=300)
    ton: Literal["formel", "cordial", "neutre"] = "formel"


class ReportRequest(BaseModel):
    document_ids: list[str] = Field(..., description="IDs des documents à analyser")
    prompt: str = Field(..., min_length=1, description="Instruction utilisateur")
    model: str | None = Field(default=None, description="Modèle Ollama — vide = « Auto » (routage par usage : usage_models.rapport)")
    output_format: str = Field(default="markdown", description="markdown | text")
    mode: str | None = Field(default="rapport_libre", description="rapport_libre | classement | comparatif | wiki | courrier…")
    courrier: CourrierChamps | None = Field(default=None, description="Mode « courrier » : genre, destinataire, objet, ton")


class TemplateFillRequest(BaseModel):
    document_ids: list[str] = Field(..., description="IDs des documents sources")
    template_id: str = Field(..., description="ID du template à remplir")
    instructions: str | None = Field(default=None, description="Instructions supplémentaires")
    model: str | None = Field(default=None, description="Modèle Ollama")


def _dates_doc(doc: Document) -> str:
    """Suffixe « (créé le … · modifié le …) » pour l'en-tête d'un document dans le contexte LLM."""
    from utils.file_utils import creation_date_from_tika

    parts = []
    creation = creation_date_from_tika(doc.tika_metadata)
    if creation:
        parts.append(f"créé le {creation[:10]}")
    if doc.date_modification_fichier:
        parts.append(f"modifié le {doc.date_modification_fichier.date().isoformat()}")
    return f" ({' · '.join(parts)})" if parts else ""


def _message_extraits_ged(contexte: str) -> str:
    """Message système du chat GED : consigne + cadre « donnée non fiable » + extraits entre délimiteurs."""
    return prompts.texte_cadre("chat.ged.extraits") + "\n\n" + prompts.encadrer_donnee(contexte, "extraits GED")


def _construire_contexte(docs: list[Document], prompt: str, max_chars: int = 80000) -> str:
    """
    Construit le contexte LLM à partir des documents sélectionnés, dans `max_chars` caractères
    (marge de 200 pour l'en-tête d'instruction), puis ajoute l'instruction.
    """
    contexte_docs = assembler_documents(
        docs, max_chars, entete=lambda d: f"\n--- Document : {d.nom}{_dates_doc(d)} ---\n",
        marge=200, marque_budget="\n[... document tronqué ...]",
    )
    return f"{contexte_docs}\n\n--- Instruction ---\n{prompt}"


def _construire_contexte_encadre(docs: list[Document], prompt: str, max_chars: int = 80000) -> str:
    """
    Comme `_construire_contexte` (inchangé : sortie figée par tests/test_contexte_ia.py), mais le bloc
    des documents est placé entre délimiteurs « donnée non fiable » ; l'instruction reste HORS du bloc.
    """
    complet = _construire_contexte(docs, prompt, max_chars)
    suffixe = f"\n\n--- Instruction ---\n{prompt}"
    bloc = complet[: len(complet) - len(suffixe)] if complet.endswith(suffixe) else complet
    return f"{prompts.encadrer_donnee(bloc, 'documents')}{suffixe}"


async def _resoudre_modele(demande: str | None, usage: str = "rapport") -> str:
    """Adaptateur : le NOM du modèle résolu (voir `_resoudre_complet`)."""
    return (await _resoudre_complet(demande, usage)).nom


async def _resoudre_complet(demande: str | None, usage: str = "rapport") -> "modeles_externes.ModeleResolu":
    """
    Modèle à utiliser pour un `usage` (rapport, chat…) — **validé AVANT d'ouvrir le flux**.

    `/generate` **streame** (SSE) : contrairement à l'enrichissement (`extraction.py`), on ne peut
    pas « basculer au modèle suivant » dans un `except` une fois le flux commencé. On valide donc
    en amont, tant qu'on peut encore choisir.

    Règles :
      - demande vide/None → **« Auto »** : routage par usage (`usage_models[usage]`) ;
      - demande **installée** → respectée (choix explicite de l'utilisateur) ;
      - demande **absente d'Ollama** (modèle supprimé, état client périmé, modèle GECO) → refus
        400 par `resoudre_modele_interactif` : plus de remplacement silencieux ;
      - défaut **absent d'Ollama** en « Auto » → 1er candidat installé de la même famille + trace.

    `model_candidates` ne renvoie que des modèles **réellement installés**, et retombe sur les
    modèles configurés si Ollama est injoignable → on ne bloque pas sur une panne réseau.
    """
    # Garde-fou serveur (plan liste-modeles) : un modèle EXPLICITE absent d'Ollama, ou connu de GECO,
    # est refusé en 400 — il n'est plus remplacé en silence par un modèle « de la même famille ».
    # Le repli ci-dessous ne sert donc plus que pour « Auto » (défaut configuré désinstallé).
    resolu = await modeles_externes.resoudre_modele_interactif(demande, usage)
    if resolu.est_geco:                     # GECO : résolu, vérifié dans la liste — rien à « réparer »
        return resolu
    if resolu.explicite:                    # contrôlée par le garde-fou ci-dessus : respectée telle quelle
        return modeles_externes.ModeleResolu(resolu.nom, modeles_externes.ORIGINE_MATO, explicite=True)
    return await _auto_local(usage)


async def _auto_local(usage: str = "rapport") -> "modeles_externes.ModeleResolu":
    """« Auto » LOCAL : le défaut configuré pour l'usage s'il est installé, sinon le meilleur candidat
    installé ; Ollama muet → le défaut tel quel (l'erreur « IA injoignable » viendra de l'envoi)."""
    from services.ollama_service import est_geco
    defaut = runtime_config.model_for(usage)
    if est_geco(defaut):
        raise HTTPException(status_code=400, detail=(
            f"Le modèle configuré pour l'usage « {usage} » est un modèle GECO : refusé (les réglages "
            "« Auto » restent sur un modèle MATO). Corrigez-le dans les Paramètres."))
    candidats = await runtime_config.model_candidates(usage)
    mato = modeles_externes.ORIGINE_MATO
    if not candidats:                       # Ollama injoignable / aucun modèle de cette famille listé
        return modeles_externes.ModeleResolu(defaut, mato, explicite=False)
    if defaut not in candidats:
        log.warning("Modèle par défaut non installé — bascule", usage=usage, defaut=defaut, retenu=candidats[0])
        return modeles_externes.ModeleResolu(candidats[0], mato, explicite=False)
    return modeles_externes.ModeleResolu(defaut, mato, explicite=False)


async def _resoudre_courrier(demande: str | None) -> "modeles_externes.ModeleResolu":
    """Modèle d'un courrier (25/11/2026) : « Auto » reste LOCAL même quand l'IA GECO est activée — un
    courrier porte presque toujours des données personnelles (santé, famille, employeur). Un modèle
    choisi EXPLICITEMENT suit les règles habituelles (GECO compris, réservé à l'administrateur)."""
    if (demande or "").strip():
        return await _resoudre_complet(demande)
    return await _auto_local("rapport")


# Consigne système des rapports. Les modèles de RAISONNEMENT (Qwen3.6-35B) déversent sinon leur
# « chain-of-thought » — souvent en anglais (« Here's a thinking process: 1. Analyze… ») — dans la
# sortie. On leur impose une réponse directe, en français, sans préambule ni réflexion visible.
def _bloc_sources(sources: list[dict] | None) -> str:
    """Bloc Markdown « Sources » ajouté À LA FIN du rapport. Vide si aucun document."""
    if not sources:
        return ""
    lignes = "\n".join(f"- {s.get('nom', '?')}" for s in sources)
    n = len(sources)
    return f"\n\n---\n\n**Sources** *({n} document{'s' if n > 1 else ''})* :\n{lignes}\n"


def _titre_rapport(contenu: str, prompt: str) -> str:
    """Titre de l'historique : 1er titre Markdown, sinon début du prompt, sinon générique."""
    for ligne in contenu.split("\n"):
        if ligne.strip().startswith("#"):
            return ligne.lstrip("# ").strip()[:120]
    if prompt.strip():
        return prompt.strip()[:80]
    return "Rapport"


async def _archiver_rapport(titre: str, mode: str, prompt: str, modele: str,
                            contenu: str, sources: list[dict] | None) -> None:
    """Enregistre le rapport terminé dans l'historique persistant (table `rapports`)."""
    from database import AsyncSessionLocal
    from models.rapport import Rapport
    try:
        async with AsyncSessionLocal() as db:
            db.add(Rapport(
                titre=titre, mode=mode, prompt=prompt, modele=modele,
                contenu=contenu, nb_caracteres=len(contenu), sources=sources or [],
            ))
            await db.commit()
    except Exception as e:  # noqa: BLE001 — l'archivage ne doit jamais faire échouer la génération
        log.warning("Archivage du rapport dans l'historique échoué", erreur=str(e))


# La génération elle-même est le handler `rapport` du worker durable : services/rapport_jobs.py.


# Statut du chat → statut du journal d'activité (`audit_events`).
_STATUT_AUDIT_CHAT = {"ok": "success", "erreur": "error", "interrompue": "cancelled"}


def _detail_audit_chat(*, modele: str, mode: str, geco: bool, consigne: str | None, nb_messages: int,
                       nb_chars_question: int, nb_chars_reponse: int, nb_sources: int,
                       documentaire: bool, question_id: str | None) -> dict:
    """
    Détail de la ligne « chat » du journal d'activité. **Aucun contenu** (décision de Thomas,
    24/11/2026) : ni la question, ni la réponse, ni les noms des documents — seulement des tailles,
    des réglages et des compteurs. Le texte d'une question ne vit que dans le journal des questions
    (plan RAG, B2), qui a ses propres règles d'accès et de conservation.
    """
    return {"modele": modele, "ged_mode": mode, "geco": geco, "consigne": consigne,
            "nb_messages": nb_messages, "nb_chars_question": nb_chars_question,
            "nb_chars_reponse": nb_chars_reponse, "nb_sources": nb_sources,
            "documentaire": documentaire, "question_id": question_id}


@router.post("/generate/chat")
async def chat(body: ChatRequest, request: Request):
    """
    Dialogue LIBRE avec l'IA (aide à la rédaction, questions, brouillon de mail…), **sans lien
    avec la GED**. Modèle = celui fourni, sinon le **modèle par défaut des Paramètres**. Réponse
    en **streaming texte** (le frontend lit le flux au fil de l'eau). `think=False` pour éviter le
    raisonnement déversé par les modèles de type Qwen.
    """
    import time as _time

    # Résolution ROBUSTE : si le modèle demandé/par défaut n'est plus installé (supprimé côté
    # Ollama), on bascule sur un modèle texte réellement présent → plus de « IA injoignable »
    # à cause d'une config périmée. (Même garde que les rapports.)
    if body.consigne_systeme is not None and body.consigne_systeme not in CONSIGNES_CHAT:
        raise HTTPException(status_code=422, detail=f"Consigne système inconnue : {body.consigne_systeme}")
    resolu = await _resoudre_complet((body.model or "").strip() or None, "chat")
    modele = resolu.nom
    messages = [{"role": m.role, "content": m.content} for m in body.messages]
    if body.consigne_systeme:
        # Même place qu'avant A6 (le frontend l'envoyait en tête) : premier message, rôle système.
        messages = [{"role": "system", "content": prompts.texte(body.consigne_systeme)}] + messages
    derniere = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    mode = _mode_ged(body)
    log.info("Chat — requête reçue", modele=modele, ged_mode=mode,
             nb_messages=len(messages), nb_chars_question=len(derniere))

    # Appui sur la GED (RAG) : message SYSTÈME en tête avec des extraits pertinents pour la dernière
    # question. "jamais" → aucun appel à qa_service ; "auto" → seulement si la question semble
    # documentaire (pré-détection sans LLM, puis `comprendre`) ; "toujours" → systématique.
    ctx = _AUCUN_CONTEXTE
    recherche_ged = bool(derniere) and mode != "jamais" and (
        mode == "toujours" or _question_peut_etre_documentaire(derniere))
    if recherche_ged:
        ctx = await _contexte_ged(derniere, auto=(mode == "auto"))
    # Réponse déjà validée pour une question proche (plan RAG, B5) : donnée à l'IA comme appui, et
    # annoncée à l'écran (en-tête `X-Rag-Fiche`). Pas en « Jamais » : ce mode ignore la GED.
    fiche = None
    if derniere and mode != "jamais":
        from services import reponses_validees
        fiche = await reponses_validees.trouver_isole(derniere, journal_questions.auteur_de(request))
    if fiche:
        messages = [{"role": "system", "content": prompts.rendre_cadre(
            "chat.fiche_validee", date=_date_fr(fiche["date"]),
            sources=", ".join(str(s.get("nom") or "?") for s in fiche["sources"]) or "—",
            question=prompts.encadrer_donnee(fiche["question"][:500], "question validée"),
            reponse=prompts.encadrer_donnee(fiche["reponse"][:_FICHE_MAX], "réponse validée"))}] + messages
    if ctx.contexte:
        messages = [{"role": "system", "content": _message_extraits_ged(ctx.contexte)}] + messages
    elif ctx.documentaire and not fiche:
        # Question documentaire sans aucun extrait : on interdit d'inventer (étape 2 du plan).
        messages = [{"role": "system", "content": prompts.texte_cadre("chat.ged.vide")}] + messages
        log.info("Chat — question documentaire sans extrait", mode=mode)

    if resolu.est_geco:   # 413 AVANT envoi ; le journal « sortie_geco » est écrit par l'envoi lui-même
        modeles_externes.exiger_taille(sum(len(m["content"].encode("utf-8")) for m in messages))

    # Journal des questions (plan RAG, B2) : seulement quand la GED peut intervenir (Auto, Toujours) —
    # « Jamais » (et la page IA Internet, le diagnostic) n'a pas de sources à juger. La ligne est
    # ouverte AVANT le flux pour que son identifiant parte dans les en-têtes (retours B3), puis close
    # à la fin avec la réponse.
    qid = None
    if derniere and mode != "jamais":
        cles = [body.consigne_systeme]
        if recherche_ged:
            cles.append("qa.comprendre")
        cles.append("chat.ged.extraits" if ctx.contexte else "chat.ged.vide" if ctx.documentaire and not fiche else None)
        if fiche:
            cles.append("chat.fiche_validee")
        qid = await journal_questions.ouvrir(
            origine="chat", auteur=journal_questions.auteur_de(request), question=derniere,
            reglages={"ged_mode": mode, "modele_demande": (body.model or "").strip() or None,
                      "documentaire": ctx.documentaire, "nb_messages": len(body.messages),
                      "fiche": fiche["question_id"] if fiche else None},
            sources=ctx.sources if ctx.contexte else [], modele=modele, prompts_cles=cles)

    # Journal d'activité : l'auteur est lu ICI, dans le contexte de la requête — le corps du flux
    # s'exécute plus tard, et on ne parie pas sur la propagation du contexte jusque-là.
    auteur = audit.auteur_courant()

    async def flux():
        t0 = _time.monotonic()
        nb_chars = 0
        morceaux: list[str] = []
        statut = "ok"
        try:
            # La marque d'envoi GECO s'ouvre DANS le générateur : le corps du flux s'exécute hors du
            # contexte de la route (sans effet pour un modèle MATO).
            with resolu.sortie("/api/generate/chat"):
                async for chunk in OllamaService().chat_stream(messages, model=modele, think=False):
                    nb_chars += len(chunk)
                    if qid and nb_chars <= journal_questions.REPONSE_MAX:
                        morceaux.append(chunk)
                    yield chunk
        except ErreurGeco as e:   # refus / échec GECO : le message français, sans « IA injoignable »
            statut = "erreur"
            log.error("Chat — envoi GECO échoué", erreur=str(e), modele=modele, ged_mode=mode)
            morceaux.append(f"\n\n⚠️ {e}")   # journal (B2) : la réponse telle que l'utilisateur l'a vue
            yield morceaux[-1]
        except Exception as e:  # noqa: BLE001 — on informe l'utilisateur dans le flux
            statut = "erreur"
            log.error("Chat — streaming échoué", erreur=str(e), modele=modele, ged_mode=mode)
            morceaux.append(f"\n\n⚠️ IA injoignable ({e}).")
            yield morceaux[-1]
        except (asyncio.CancelledError, GeneratorExit):   # le navigateur a coupé (bouton Arrêter)
            statut = "interrompue"
            raise
        finally:
            duree = int((_time.monotonic() - t0) * 1000)
            log.info("Chat — terminé", statut=statut, modele=modele, ged_mode=mode,
                     nb_chars_reponse=nb_chars, duree_ms=duree)
            # Protégé de l'annulation : sans ça, une réponse interrompue resterait « en cours » (B2) et
            # n'aurait pas sa ligne d'activité.
            with anyio.CancelScope(shield=True):
                if qid:
                    await journal_questions.clore(qid, reponse="".join(morceaux), statut=statut, duree_ms=duree)
                # UNE ligne par message, SANS contenu (décision du 24/11/2026). `emit` ne lève jamais :
                # un journal en panne ne casse pas le chat.
                await audit.emit(
                    "chat", _STATUT_AUDIT_CHAT.get(statut, "info"), cible=modele, duree_ms=duree, auteur=auteur,
                    message=f"Message au chat ({nb_chars} caractères en réponse)",
                    detail=_detail_audit_chat(
                        modele=modele, mode=mode, geco=resolu.est_geco, consigne=body.consigne_systeme,
                        nb_messages=len(body.messages), nb_chars_question=len(derniere),
                        nb_chars_reponse=nb_chars, nb_sources=len(ctx.sources) if ctx.contexte else 0,
                        documentaire=ctx.documentaire, question_id=qid))

    entetes = _entetes_ged(ctx)
    if qid:
        entetes["X-Rag-Question"] = qid
    if fiche:
        entetes["X-Rag-Fiche"] = _entete_fiche(fiche)
    return StreamingResponse(flux(), media_type="text/plain; charset=utf-8", headers=entetes)


@router.post("/generate/report")
async def generate_report(
    request: ReportRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Met la génération d'un rapport en file (tâche durable du worker, prioritaire sur les lots).
    Retourne un job_id à utiliser avec /generate/stream/{job_id}.
    """
    # Documents OPTIONNELS : un tuto wiki peut être rédigé « from scratch » (prompt seul).
    docs = []
    if request.document_ids:
        doc_uuids = []
        for doc_id in request.document_ids:
            try:
                doc_uuids.append(uuid.UUID(doc_id))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"ID invalide : {doc_id}")

        result = await db.execute(
            select(Document).where(Document.id.in_(doc_uuids))
        )
        docs = result.scalars().all()

        if not docs:
            raise HTTPException(status_code=404, detail="Aucun document trouvé")

    docs_sans_texte = [d.nom for d in docs if not d.texte_extrait]
    if docs_sans_texte:
        log.warning("Documents sans texte extrait", noms=docs_sans_texte)

    # Modèle validé AVANT la mise en file (cf. `_resoudre_modele`) : jamais un modèle désinstallé.
    est_courrier = request.mode == "courrier"
    resolu = await (_resoudre_courrier(request.model) if est_courrier else _resoudre_complet(request.model))
    model = resolu.nom

    # Courrier : la demande est mise en forme (expéditeur, destinataire, objet, ton) avec les
    # consignes du registre ; le job reçoit sa consigne système et son titre.
    prompt_job, extras = request.prompt, {}
    if est_courrier:
        from services import courrier
        c = request.courrier or CourrierChamps()
        prompt_job = courrier.consigne(c.genre, c.destinataire, c.objet, c.ton, request.prompt,
                                       courrier.lire_profil())
        extras = {"systeme_cle": "courrier.systeme", "titre": courrier.titre(c.genre, c.objet, c.destinataire),
                  "courrier_genre": c.genre}

    # Sources = {id, nom} : nom listé en fin de rapport (traçabilité dans les exports) ET id archivé
    # dans l'historique (même si le document est supprimé plus tard). Le contexte est reconstruit
    # par le worker à partir des ids : on n'embarque pas 80 000 caractères dans les paramètres.
    sources = [{"id": str(d.id), "nom": d.nom} for d in docs]
    from services import job_worker
    job_id = await job_worker.enqueue(db, "rapport", {
        "document_ids": [s["id"] for s in sources],
        "prompt": prompt_job,
        "model": model,
        "mode": request.mode or "rapport_libre",
        "output_format": request.output_format,
        "sources": sources,
        "cible": (extras.get("titre") or request.prompt or "")[:80],
        **extras,
        **modeles_externes.marque_origine(resolu),   # recontrôlée par le worker avant l'envoi
    })
    await db.commit()

    log.info("Génération rapport lancée", job_id=job_id, nb_docs=len(docs), model=model)
    return {
        "job_id": job_id,
        "statut": "en_attente",
        "nb_documents": len(docs),
        "model": model,
        "stream_url": f"/api/generate/stream/{job_id}",
    }


@router.get("/generate/stream/{job_id}")
async def stream_rapport(job_id: str, db: AsyncSession = Depends(get_db)):
    """
    Stream SSE du rapport en cours de génération.
    Le client reçoit les chunks au fur et à mesure.

    Format SSE :
      data: {"chunk": "...", "done": false}
      data: {"chunk": "", "done": true, "rapport_complet": "..."}
    """
    try:
        uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de job invalide")

    # Vérifier que le job existe
    result = await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job non trouvé")

    async def event_generator():
        """
        Relit le rapport partiel EN BASE à chaque tour : n'importe quel process uvicorn peut servir
        ce flux. Un commentaire SSE part toutes les ~15 s de silence (attente dans la file, chargement
        à froid du modèle) : sans lui, le proxy nginx coupe un flux muet au bout de 60 s.
        """
        from database import AsyncSessionLocal

        position_envoyee = 0
        attente, max_attente = 0.0, 3600.0   # chargement à froid d'un gros modèle + rédaction longue
        depuis_signal = 0.0

        while attente < max_attente:
            async with AsyncSessionLocal() as db2:
                row = (await db2.execute(
                    select(Job.statut, Job.erreur, Job.resultat).where(Job.id == uuid.UUID(job_id))
                )).one_or_none()
            if row is None:
                yield f"data: {json.dumps({'chunk': '', 'done': True, 'statut': 'failed', 'erreur': 'Job introuvable'})}\n\n"
                return
            statut, erreur, resultat = row
            contenu_actuel = (resultat or {}).get("rapport") or ""

            nouveau_contenu = contenu_actuel[position_envoyee:]
            if nouveau_contenu:
                yield f"data: {json.dumps({'chunk': nouveau_contenu, 'done': False})}\n\n"
                position_envoyee = len(contenu_actuel)
                depuis_signal = 0.0

            if statut in ("completed", "failed", "cancelled"):
                # Contrat inchangé pour le frontend : en échec, `rapport_complet` porte le message
                # d'erreur (c'est lui qui s'affiche), `erreur` la cause technique.
                rapport_final = contenu_actuel if statut == "completed" else (
                    f"[Erreur de génération — {erreur or 'génération interrompue'}]")
                yield "data: " + json.dumps({
                    "chunk": "", "done": True, "statut": statut,
                    "rapport_complet": rapport_final, "erreur": erreur,
                }) + "\n\n"
                return

            await asyncio.sleep(0.5)
            attente += 0.5
            depuis_signal += 0.5
            if depuis_signal >= 15:
                yield ": attente\n\n"   # commentaire SSE, ignoré par EventSource
                depuis_signal = 0.0

        # Délai dépassé : le rapport continue côté worker, il sera dans l'historique.
        yield f"data: {json.dumps({'chunk': '', 'done': True, 'statut': 'timeout'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Désactiver le buffering Nginx
        },
    )


@router.get("/generate/status/{job_id}")
async def get_generation_status(job_id: str, db: AsyncSession = Depends(get_db)):
    """Statut d'un job de génération (sans le contenu du rapport)."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de job invalide")

    result = await db.execute(select(Job).where(Job.id == job_uuid))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job non trouvé")

    # Progression approximative : taille du texte déjà écrit en base par le worker.
    nb_chars = int((job.resultat or {}).get("nb_chars") or 0)

    return {
        "job_id": job_id,
        "statut": job.statut,
        "nb_chars_generes": nb_chars,
        "erreur": job.erreur,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.post("/generate/fill-template")
async def fill_template(
    request: TemplateFillRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Remplit un template DOCX (tâche durable) : renvoie un `job_id` immédiatement. Une fois
    le job `completed`, le fichier est récupérable via `GET /generate/fill-template/download/{job_id}`.
    """
    if not request.document_ids:
        raise HTTPException(status_code=400, detail="Aucun document sélectionné")
    if not request.template_id:
        raise HTTPException(status_code=422, detail="template_id requis")

    from services import job_worker
    # Même garde que /generate/report : ne jamais figer dans le job un modèle désinstallé.
    resolu = await _resoudre_complet(request.model)
    model = resolu.nom
    job_id = await job_worker.enqueue(db, "fill_template", {
        "document_ids": request.document_ids,
        "template_id": request.template_id,
        "instructions": request.instructions,
        "model": model,
        **modeles_externes.marque_origine(resolu),
    })
    await db.commit()
    log.info("Remplissage template mis en file (job durable)", job_id=job_id)
    return {"job_id": job_id, "statut": "pending"}


@router.get("/generate/fill-template/download/{job_id}")
async def download_filled_template(job_id: str, db: AsyncSession = Depends(get_db)):
    """Télécharge le DOCX produit par un job `fill_template` terminé."""
    import os

    from fastapi.responses import FileResponse

    try:
        job = await db.get(Job, uuid.UUID(job_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de job invalide")
    if not job or job.type != "fill_template":
        raise HTTPException(status_code=404, detail="Job de remplissage non trouvé")
    if job.statut != "completed":
        raise HTTPException(status_code=409, detail=f"Job non terminé (statut : {job.statut})")

    res = job.resultat or {}
    chemin = res.get("path")
    if not chemin or not os.path.exists(chemin):
        raise HTTPException(status_code=404, detail="Fichier généré introuvable")
    return FileResponse(
        path=chemin,
        filename=res.get("filename", "document-rempli.docx"),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
