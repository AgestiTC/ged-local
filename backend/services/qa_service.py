"""
Q&R — Service « Poser une question » (E8, Phase 1 MVP « emploi »)
================================================================
Répond à une question en langage naturel sur la GED, avec raisonnement entités + dates :
  ① COMPRENDRE  (LLM json) : question → {intent, personnes, organisations, période, type_piece}
  ② RÉCUPÉRER   : recherche par SIGNAUX (pas la phrase brute) — c'est ce qui fait échouer
                  l'Hybride sur une question (gate de pertinence). Réutilise services/search_service.
  ③ EXTRAIRE    (LLM json, mis en cache) : pour chaque candidat → {employeur, salarié, période}
  ④ AGRÉGER     (fonctions pures) : employeur-à-une-date · durée = min/max des paies
  ⑤ RÉPONDRE    : **gabarit déterministe** (aucune invention) — la réponse ne cite QUE des faits
                  présents dans des documents ; sinon « je n'ai pas trouvé » + docs approchants.

100 % local (Ollama). Le raisonnement temporel est isolé dans `qa_temporal` (pur, testé).
"""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date

from logger import get_logger
from services import prompts
from services import qa_temporal as qt
from services.ollama_service import ErreurGeco, OllamaService
from utils.json_ia import lire_objet

log = get_logger(__name__)

MAX_CANDIDATS = 8           # documents examinés (borne les appels LLM d'extraction ~ le temps de réponse)
TXT_MAX = 6000              # troncature du texte extrait envoyé à l'extraction
_TYPES_DEFAUT = ["fiche de paie", "bulletin de salaire"]

# Faits extraits par document (③), gardés EN BASE (`faits_documents`, plan RAG B6) : une question
# rejouée, ou deux questions partageant un document, ne repaient pas l'appel LLM — même après un
# redémarrage, et quel que soit le processus du backend qui répond. Une ligne ne sert que pour le
# même texte envoyé ET le même prompt (empreintes) ; un échec n'est jamais gardé.
EXTRACTION = "qa.extraire"

# Prompts : registre `services/prompts.py`, clés « qa.comprendre » et « qa.extraire ».



def _norm(s: str | None) -> str:
    return (s or "").strip().lower()


# ─── ① Compréhension ──────────────────────────────────────────────────────────
async def comprendre(question: str, model: str) -> dict:
    """Question NL → intent structuré (LLM). Résilient : renvoie un intent minimal si l'IA échoue."""
    try:
        with prompts.usage_pour("qa.comprendre"):
            rep = await OllamaService().generate(
                f"{prompts.texte_cadre('qa.comprendre')}\n\nQuestion : {question}", model=model, format="json"
            )
        data = lire_objet(rep) or {}
    except ErreurGeco:
        raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
    except Exception as exc:  # noqa: BLE001 — on dégrade au lieu d'échouer
        log.warning("Q&R : compréhension échouée", erreur=str(exc))
        data = {}
    intent = {
        "intent": str(data.get("intent") or "autre"),
        "personnes": [str(p).strip() for p in (data.get("personnes") or []) if str(p).strip()],
        "organisations": [str(o).strip() for o in (data.get("organisations") or []) if str(o).strip()],
        "type_piece": [str(t).strip() for t in (data.get("type_piece") or []) if str(t).strip()],
        "periode": data.get("periode") if isinstance(data.get("periode"), dict) else {},
    }
    return intent


def cible_periode(intent: dict, question: str) -> tuple[date, date] | None:
    """Plage de dates visée : d'abord l'`intent.periode` (LLM), à défaut parsing FR de la question."""
    per = intent.get("periode") or {}
    deb = qt.parse_date_iso(str(per.get("debut") or ""))
    fin = qt.parse_date_iso(str(per.get("fin") or ""))
    if deb:
        f = fin or deb
        return qt.normaliser_periode(deb.year, deb.month)[0], qt.normaliser_periode(f.year, f.month)[1]
    return qt.periode_depuis_texte(question)


# ─── ② Récupération ciblée ────────────────────────────────────────────────────
def requetes_recherche(intent: dict) -> list[str]:
    """
    Construit les requêtes à partir des SIGNAUX (personnes + type de pièce + organisations),
    JAMAIS de la question brute — c'est ce qui contourne le gate de pertinence. Fonction pure.
    """
    types = intent.get("type_piece") or _TYPES_DEFAUT
    personnes = intent.get("personnes") or []
    orgs = intent.get("organisations") or []
    reqs: list[str] = []
    # Le nom de la PERSONNE seul en premier → fait remonter les documents qui la mentionnent
    # vraiment (CV, pièce d'identité, courrier…), pas seulement ceux du bon type de pièce.
    reqs += personnes[:2]
    for t in types[:2]:
        if personnes:
            reqs += [f"{t} {p}" for p in personnes[:1]]
        else:
            reqs.append(t)
        for o in orgs[:1]:
            reqs.append(f"{t} {o}")
    # Dédup en gardant l'ordre.
    vus, uniques = set(), []
    for r in reqs:
        if r.lower() not in vus:
            vus.add(r.lower())
            uniques.append(r)
    return uniques[:5] or _TYPES_DEFAUT[:1]


async def recuperer(intent: dict, db) -> list[dict]:
    """
    Recherche hybride sur les requêtes-signaux, union des candidats, top N. Renvoie des **dicts
    plats** (détachés de la session) pour pouvoir fermer la session avant l'extraction LLM.
    """
    from services.search_service import recherche_hybride

    scores: dict[str, float] = {}
    cos_abs: dict[str, float] = {}     # cosinus ABSOLU (0-1) → % de pertinence affichable, non relatif
    infos: dict[str, dict] = {}
    # Plan doc-applis, étape 3 : un doc d'appli déjà publié dans le wiki n'est pas cité une 2ᵉ fois.
    from services.doc_applications import ids_publies_dans_wiki
    exclure = await ids_publies_dans_wiki(db)
    for req in requetes_recherche(intent):
        # La recherche de la GED (plan RAG, B1). Pas de mesure de cosinus en plus : le mode
        # Question ne passe pas par le gate, son tri suit le score combiné.
        h = await recherche_hybride(req, db, limit=8, mesurer_cosinus=False, exclure=exclure)
        sem = h.sens
        for doc, meta, s in h.candidats:
            did = str(doc.id)
            scores[did] = scores.get(did, 0.0) + s
            if did not in infos:
                # `meta_texte` = résumé + tags + mots-clés + entités IA aplaties. Sert au filtre
                # « mention de la personne » (une IMAGE n'a pas de texte extrait : le nom n'est
                # que là) et enrichit le contexte.
                mt = []
                if meta:
                    if meta.resume:
                        mt.append(meta.resume)
                    if meta.tags:
                        mt.append(" ".join(meta.tags))
                    if meta.mots_cles:
                        mt.append(" ".join(meta.mots_cles))
                    if isinstance(meta.entites, dict):
                        for vals in meta.entites.values():
                            if isinstance(vals, list):
                                mt.append(" ".join(str(x) for x in vals))
                infos[did] = {
                    "id": did, "nom": doc.nom, "extension": doc.extension,
                    "texte": (doc.texte_extrait or "")[:TXT_MAX],
                    "meta_texte": " ".join(mt),
                    "categorie": meta.categorie if meta else None,
                }
        for doc, _, s in sem:   # meilleur cosinus absolu vu pour ce doc
            did = str(doc.id)
            cos_abs[did] = max(cos_abs.get(did, 0.0), s)
    ordre = sorted(scores, key=lambda d: scores[d], reverse=True)[:MAX_CANDIDATS]
    # Pertinence 0-100 = **force de correspondance** à la requête (plein-texte + sémantique combinés,
    # normalisée sur le meilleur du lot). Le cosinus SEUL sous-estimait les correspondances par NOM :
    # un contrat contenant « Fanny Jovignot » n'est pas *sémantiquement* proche du nom → cosinus ≈ 0 →
    # il tombait à tort en « < 25 % » alors qu'il contient le nom. Le score combiné le reflète.
    max_combine = max((scores[d] for d in ordre), default=1.0) or 1.0
    for did in ordre:
        infos[did]["score"] = round(scores[did], 3)
        infos[did]["pertinence"] = round(100 * scores[did] / max_combine)
    return [infos[did] for did in ordre]


# ─── ③ Extraction ancrée (par document, mise en cache) ────────────────────────
def _periode_extraite(deb: str | None, fin: str | None, nom: str) -> tuple[date, date] | None:
    """Période (date,date) à partir des champs LLM (AAAA-MM) ; repli sur le nom de fichier (si année réelle)."""
    d = qt.parse_date_iso(str(deb or ""))
    f = qt.parse_date_iso(str(fin or "")) or d
    if d and f:
        return qt.normaliser_periode(d.year, d.month)[0], qt.normaliser_periode(f.year, f.month)[1]
    pf = qt.periode_fichier(nom)
    return pf if (pf and pf[0].year > 1900) else None


def empreinte(*parties: str) -> str:
    """SHA-256 hexadécimal de parties de texte (séparateur sans ambiguïté). Fonction pure."""
    h = hashlib.sha256()
    for p in parties:
        h.update(p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def faits_vers_json(fait: dict) -> dict:
    """Faits → JSON stockable (la période (date, date) devient deux dates ISO). Fonction pure."""
    per = fait.get("periode")
    return {**fait, "periode": [per[0].isoformat(), per[1].isoformat()] if per else None}


def faits_depuis_json(d: dict) -> dict:
    """Inverse de `faits_vers_json`. Une période illisible est ignorée (faits gardés). Fonction pure."""
    per = d.get("periode")
    try:
        periode = (date.fromisoformat(per[0]), date.fromisoformat(per[1])) if per else None
    except (TypeError, ValueError, IndexError):
        periode = None
    return {"est_paie": bool(d.get("est_paie")), "employeur": d.get("employeur"),
            "salarie": d.get("salarie"), "periode": periode}


def _uuid(did: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(did))
    except ValueError:
        return None


async def _lire_faits(did: str, emp_texte: str, emp_prompt: str) -> dict | None:
    """Faits gardés pour CE texte et CE prompt, sinon None. Une base indisponible = pas de faits (on relit)."""
    doc_id = _uuid(did)
    if doc_id is None:
        return None
    from database import AsyncSessionLocal
    from models.fait_document import FaitDocument
    try:
        async with AsyncSessionLocal() as db:
            ligne = await db.get(FaitDocument, (doc_id, EXTRACTION))
            if ligne and ligne.empreinte_texte == emp_texte and ligne.empreinte_prompt == emp_prompt:
                return faits_depuis_json(ligne.faits or {})
    except Exception as exc:  # noqa: BLE001 — la mémoire des faits ne doit jamais faire échouer une question
        log.warning("Q&R : lecture des faits gardés impossible", doc=did, erreur=str(exc))
    return None


async def _ecrire_faits(did: str, emp_texte: str, emp_prompt: str, modele: str, fait: dict) -> None:
    """Garde (ou remplace) les faits du document. Ne lève jamais : au pire, on relira la prochaine fois."""
    doc_id = _uuid(did)
    if doc_id is None:
        return
    from sqlalchemy.exc import IntegrityError

    from database import AsyncSessionLocal
    from models.fait_document import FaitDocument
    valeurs = {"empreinte_texte": emp_texte, "empreinte_prompt": emp_prompt,
               "version_prompt": prompts.version_servie(EXTRACTION), "modele": modele,
               "faits": faits_vers_json(fait)}
    try:
        async with AsyncSessionLocal() as db:
            ligne = await db.get(FaitDocument, (doc_id, EXTRACTION))
            if ligne is None:
                db.add(FaitDocument(document_id=doc_id, extraction=EXTRACTION, **valeurs))
            else:
                for k, v in valeurs.items():
                    setattr(ligne, k, v)
            await db.commit()
    except IntegrityError:
        # L'autre processus vient d'écrire la même ligne, ou le document a été supprimé entre-temps.
        log.info("Q&R : faits déjà gardés ou document disparu", doc=did)
    except Exception as exc:  # noqa: BLE001
        log.warning("Q&R : faits non gardés", doc=did, erreur=str(exc))


async def extraire_un(cand: dict, model: str) -> dict:
    """
    Extrait les faits d'UN candidat. Déjà lus pour ce texte et ce prompt → repris de la base, sans
    appel à l'IA (B6). Résilient : faits vides si l'IA échoue (et rien n'est gardé).
    """
    did = cand["id"]
    contexte = {k: cand.get(k) for k in ("nom", "extension", "categorie", "score", "pertinence")}
    texte = cand.get("texte") or ""
    if not texte.strip():   # rien à lire : faits vides, sans IA ni base
        return {"id": did, "est_paie": False, "employeur": None, "salarie": None, "periode": None, **contexte}

    prompt = prompts.texte_cadre(EXTRACTION)
    emp_texte = empreinte(cand["nom"], texte)
    emp_prompt = empreinte(prompt)
    gardes = await _lire_faits(did, emp_texte, emp_prompt)
    if gardes is not None:
        return {"id": did, **gardes, **contexte}

    try:
        with prompts.usage_pour(EXTRACTION):
            rep = await OllamaService().generate(
                f"{prompt}\n\nNOM : {cand['nom']}\nTEXTE :\n{texte}",
                model=model, format="json",
            )
        d = lire_objet(rep) or {}
        fait = {
            "est_paie": bool(d.get("est_paie")),
            "employeur": (str(d.get("employeur")).strip() or None) if d.get("employeur") else None,
            "salarie": (str(d.get("salarie")).strip() or None) if d.get("salarie") else None,
            "periode": _periode_extraite(d.get("periode_debut"), d.get("periode_fin"), cand["nom"]),
        }
    except ErreurGeco:
        raise   # ErreurGeco : un refus définitif de GECO n'est jamais avalé (ni 2e essai : un renvoi renverrait le contenu)
    except Exception as exc:  # noqa: BLE001 — un échec n'est JAMAIS gardé : le prochain appel doit pouvoir réussir
        log.warning("Q&R : extraction échouée", doc=cand["nom"], erreur=str(exc))
        return {"id": did, "est_paie": False, "employeur": None, "salarie": None, "periode": None, **contexte}

    await _ecrire_faits(did, emp_texte, emp_prompt, model, fait)
    return {"id": did, **fait, **contexte}


async def extraire_faits(candidats: list[dict], model: str) -> list[dict]:
    """
    Extraction de TOUS les candidats en parallèle, BORNÉE à 4 appels simultanés. Au premier échec
    définitif (ex. `ErreurGeco`), les autres appels sont annulés : plus rien ne part.
    """
    import asyncio
    sem = asyncio.Semaphore(4)

    arret = False   # posé au premier échec : plus aucun nouvel appel ne doit partir

    async def un(c: dict) -> dict:
        nonlocal arret
        async with sem:
            if arret:
                raise asyncio.CancelledError()
            try:
                return await extraire_un(c, model)
            except BaseException:
                arret = True
                raise

    taches = [asyncio.ensure_future(un(c)) for c in candidats]   # chaque tâche copie le contexte (marque GECO)
    try:
        return list(await asyncio.gather(*taches))
    except BaseException:
        for t in taches:
            t.cancel()
        await asyncio.gather(*taches, return_exceptions=True)
        raise


# ─── ④ Agrégation (fonctions PURES) ───────────────────────────────────────────
def _match_org(employeur: str | None, cible: str) -> bool:
    """Correspondance souple d'employeur (inclusion insensible casse dans un sens ou l'autre)."""
    e, c = _norm(employeur), _norm(cible)
    return bool(e and c and (c in e or e in c))


def _match_personne(salarie: str | None, personnes: list[str]) -> bool:
    """
    Le salarié LU dans le document correspond-il à la personne posée ? **Anti-hallucination clé** :
    sans cette vérification, une question sur « Marie-Laure » renvoyait l'employeur d'une fiche de
    paie de « Thomas » (seule paie du corpus) — le libellé « fiche de paie » suffisait à la remonter.

    - Aucune personne ciblée → pas de filtre (True).
    - Salarié inconnu (OCR vide) → **False** : on ne peut PAS affirmer que c'est cette personne
      (on préfère « je ne sais pas » à une réponse fausse).
    - Sinon : TOUS les jetons significatifs (≥ 2 lettres) du prénom/nom demandé doivent figurer dans
      le nom du salarié (gère « Marie-Laure » → « marie », « laure » ; « Thomas » → « Thomas Martin »).
    """
    if not personnes:
        return True
    s = _norm(salarie)
    if not s:
        return False
    for p in personnes:
        jetons = [t for t in re.split(r"[\s\-]+", _norm(p)) if len(t) >= 2]
        if jetons and all(t in s for t in jetons):
            return True
    return False


def agreger(intent: dict, faits: list[dict], cible: tuple[date, date] | None) -> dict:
    """Applique la logique métier selon l'intention. Renvoie un dict de résultat structuré."""
    personnes = intent.get("personnes") or []
    # Anti-hallucination : on ne garde QUE les paies dont le salarié correspond à la personne posée.
    paies = [f for f in faits
             if f.get("est_paie") and f.get("periode") and _match_personne(f.get("salarie"), personnes)]
    intent_type = intent.get("intent")

    if intent_type == "duree_emploi":
        org = (intent.get("organisations") or [None])[0]
        concernes = [f for f in paies if (not org or _match_org(f.get("employeur"), org))]
        env = qt.agreger_periodes([f["periode"] for f in concernes])
        # Employeur affiché = celui LU dans les documents (casse correcte, ex. « LAPP MULLER SAS »)
        # plutôt que le texte brut de la question (« lapp muller »). Le plus fréquent l'emporte.
        emps = [f["employeur"] for f in concernes if f.get("employeur")]
        employeur_aff = max(set(emps), key=emps.count) if emps else (org or "cet employeur")
        return {"type": "duree_emploi", "organisation": org, "employeur_affiche": employeur_aff,
                "enveloppe": env, "duree": qt.duree_humaine(*env) if env else "", "documents": concernes}

    # défaut / "employeur_a_date" : employeur des paies couvrant la période demandée
    couvrants = [f for f in paies if cible and qt.couvre(f["periode"], cible)] if cible else paies
    employeurs, vus = [], set()
    for f in couvrants:
        emp = f.get("employeur")
        if emp and _norm(emp) not in vus:
            vus.add(_norm(emp))
            employeurs.append(emp)
    return {"type": "employeur_a_date", "cible": cible, "employeurs": employeurs, "documents": couvrants}


# ─── ⑤ Réponse (gabarit déterministe — anti-hallucination) ────────────────────
def _personne(intent: dict) -> str:
    p = (intent.get("personnes") or [None])[0]
    return (p[:1].upper() + p[1:]) if p else "cette personne"   # « thomas » → « Thomas »


def composer(intent: dict, agrege: dict) -> tuple[str, str]:
    """Compose (texte_reponse, confiance) UNIQUEMENT à partir des faits agrégés. Fonction pure."""
    personne = _personne(intent)
    docs = agrege.get("documents") or []
    n = len(docs)

    if agrege["type"] == "duree_emploi":
        env = agrege.get("enveloppe")
        org = agrege.get("employeur_affiche") or agrege.get("organisation") or "cet employeur"
        if env and n:
            deb, fin = env
            conf = "Élevée" if n >= 2 else "Moyenne"
            return (f"{personne} a travaillé chez **{org}** {agrege['duree']} — "
                    f"de {qt.libelle_periode(deb, deb)} à {qt.libelle_periode(fin, fin)} "
                    f"(d'après {n} fiche{'s' if n > 1 else ''} de paie).", conf)
        return ("", "Faible")

    # employeur_a_date
    employeurs = agrege.get("employeurs") or []
    cible = agrege.get("cible")
    quand = f" en {qt.libelle_periode(*cible)}" if cible else ""
    if len(employeurs) == 1:
        return (f"D'après {n} fiche{'s' if n > 1 else ''} de paie, {personne} travaillait chez "
                f"**{employeurs[0]}**{quand}.", "Élevée")
    if len(employeurs) > 1:
        return (f"{personne} apparaît{quand} chez plusieurs employeurs : "
                f"**{', '.join(employeurs)}** ({n} fiches de paie). À préciser.", "Moyenne")
    return ("", "Faible")


# ─── Orchestrateur ────────────────────────────────────────────────────────────
def _doc_sortie(f: dict) -> dict:
    """Projection d'un fait/candidat pour l'UI (justificatif)."""
    per = f.get("periode")
    return {
        "id": f["id"], "nom": f["nom"], "extension": f["extension"],
        "categorie": f.get("categorie"), "employeur": f.get("employeur"),
        "periode": qt.libelle_periode(*per) if per else None,
        "score": f.get("score"), "pertinence": f.get("pertinence"),
    }


async def repondre(question: str, model: str | None = None) -> dict:
    """
    Chaîne complète Q&R. Renvoie {question, intent, reponse, confiance, documents, faits_bruts}.
    `reponse` vide + confiance « Faible » = aucun fait ancré → l'UI propose un repli honnête.
    """
    import time

    from database import AsyncSessionLocal
    from services import runtime_config

    model = model or runtime_config.model_for("enrichissement")
    t0 = time.monotonic()
    intent = await comprendre(question, model)
    t_comp = time.monotonic()
    cible = cible_periode(intent, question)

    async with AsyncSessionLocal() as db:
        candidats = await recuperer(intent, db)
        # Le classement apprend des retours (plan RAG, B4) : même ajustement borné que la GED.
        from services import apprentissage_rag
        candidats, _ = apprentissage_rag.ajuster(
            candidats, await apprentissage_rag.votes_pour(question, db),
            cle=lambda c: c["id"], score=lambda c: c.get("score") or 0.0,
            avec_score=lambda c, s: {**c, "score": round(s, 3)})
    t_recup = time.monotonic()

    faits = await extraire_faits(candidats, model)
    t_extr = time.monotonic()

    agrege = agreger(intent, faits, cible)
    reponse, confiance = composer(intent, agrege)

    # Documents justificatifs = ceux qui fondent la réponse ; sinon, les candidats approchants
    # (repli honnête), triés par pertinence décroissante pour le classement en sections.
    fondants = agrege.get("documents") or []
    approchants = sorted(faits, key=lambda f: f.get("pertinence") or 0, reverse=True)
    # Quand une PERSONNE est visée, ne montrer en approchants QUE les documents qui la MENTIONNENT
    # réellement (texte ou nom) — sinon une fiche de paie d'un homonyme/tiers ressortait à 80-100 %
    # sur le seul libellé « fiche de paie ». Aucun doc mentionnant la personne → « aucun trouvé ».
    personnes = intent.get("personnes") or []
    if not reponse and personnes:
        # Inclut le résumé/tags/entités (meta_texte) → une IMAGE notée « Fanny Jovignot » (sans
        # texte extrait) est bien reconnue comme mentionnant la personne.
        txt = {c["id"]: f"{c.get('nom', '')} {c.get('texte', '')} {c.get('meta_texte', '')}"
               for c in candidats}
        approchants = [f for f in approchants if _match_personne(txt.get(f["id"], ""), personnes)]
    documents = [_doc_sortie(f) for f in (fondants if reponse else approchants)]

    # Timing PAR PHASE (identifier le poste coûteux : l'extraction domine — N appels LLM sériés GPU).
    ms = lambda a, b: int((b - a) * 1000)  # noqa: E731
    log.info("Q&R", question=question[:80], intent=intent.get("intent"),
             nb_candidats=len(candidats), nb_fondants=len(fondants), confiance=confiance,
             ms_comprendre=ms(t0, t_comp), ms_recuperer=ms(t_comp, t_recup),
             ms_extraction=ms(t_recup, t_extr), ms_total=ms(t0, time.monotonic()))
    return {
        "question": question,
        "intent": intent,
        "reponse": reponse,
        "confiance": confiance,
        "documents": documents,
        "approchant": not bool(reponse),   # True → l'UI affiche « documents approchants »
    }
