"""
Proposition de rangement d'un scan par l'IA — contrat et validation (plan scans, phase 5.1)
==========================================================================================
L'IA lit un scan de la boîte et propose : ce qu'il est (type, émetteur, date, objet), le profil,
le dossier, le nom, les tags. Ce module ne parle à AUCUN modèle : il fixe ce qu'une réponse a le
droit de dire, et la ramène à une proposition sûre.

- **liste fermée des dossiers** : la destination de chaque profil actif (résolue à la date du
  jour, comme `scan_service.ranger`) et ses sous-dossiers réels, en profondeur et en nombre bornés.
  L'IA recopie un chemin de cette liste ; une réponse hors liste est REJETÉE (on retombe sur le
  dossier du profil), jamais suivie ;
- **profil** : un profil ACTIF existant, désigné par son nom ; sinon pas de profil ;
- **date** : relue par le code (`AAAA-MM-JJ`, année plausible), sinon ignorée ;
- **nom** : PROPOSÉ PAR L'IA (décision du 25/11), nettoyé par le code (ASCII, `[A-Za-z0-9_-]`,
  longueur bornée, extension d'origine) ; inutilisable → gabarit du profil, avec `{emetteur}` /
  `{type}` / `{objet}` remplis ;
- **par utilisateur** : l'appelant ne passe que les profils VISIBLES de la personne
  (`profils_visibles` : les siens + les partagés), et `{utilisateur}` des destinations est résolu
  avec son compte DSM ; sans compte, un tel profil n'est pas proposable ;
- **tags** : courts, dédoublonnés, au plus `TAGS_MAX`.

Rien ici ne déplace un fichier : la proposition attend le clic de l'utilisateur (invariant §3).
Fonctions pures d'abord ; `destinations_candidates` lit le disque ou le NAS par un `lister`
injectable, et `calculer` (5.2) appelle l'IA LOCALE par un `appel` injectable (tests sans NAS ni
Ollama).
"""
from __future__ import annotations

import asyncio
import html
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from typing import Awaitable, Callable

from logger import get_logger
from models.scan import ScanProfil
from services import intentions, scan_service

log = get_logger(__name__)

PROFONDEUR_MAX = 2          # Factures/2026 → Factures/2026/Énergie/EDF, pas plus bas
DOSSIERS_PAR_PROFIL_MAX = 40
TAGS_MAX = 5
TAG_LONGUEUR_MAX = 40
CHAMP_LONGUEUR_MAX = 120    # type, émetteur, objet
RAISON_LONGUEUR_MAX = 300
DELAI_LISTAGE_S = 5.0
CACHE_TTL_S = 120.0

#: Lister les sous-dossiers d'un dossier (chemin complet, `smb://…` ou local) → leurs noms.
Lister = Callable[[str], Awaitable[list[str]]]


# ─── Lecture prudente des champs (pur) ─────────────────────────────────────────────────

def _cle(texte: str | None) -> str:
    """Forme de comparaison : sans accents, minuscules, sans slash final ni espaces autour."""
    return scan_service._normaliser((texte or "").strip().replace("\\", "/").rstrip("/")).strip()


def _texte(valeur: object, longueur: int = CHAMP_LONGUEUR_MAX) -> str | None:
    """Une chaîne courte, entités HTML décodées ; None si vide, « null », ou pas un scalaire."""
    if valeur is None or isinstance(valeur, (bool, dict, list)):
        return None
    t = re.sub(r"\s+", " ", html.unescape(str(valeur))).strip()
    if not t or t.lower() in {"null", "none", "inconnu", "n/a"}:
        return None
    return t[:longueur]


def lire_date(valeur: object, *, maintenant: datetime | None = None) -> datetime | None:
    """`AAAA-MM-JJ` (ou un horodatage qui commence ainsi) → date UTC ; de 1900 à l'an prochain."""
    t = _texte(valeur, 40)
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t or "")
    if not m:
        return None
    try:
        d = datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=timezone.utc)
    except ValueError:
        return None
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    return d if 1900 <= d.year <= maintenant.year + 1 else None


def annee_de_la_note(brut: object, texte: str, modifiee: datetime | None) -> object:
    """Note manuscrite : « mardi 15 décembre » n'a pas d'année, et l'IA en invente une. Si l'année proposée n'est
    pas écrite, on prend celle qui met la date au plus près de la dernière modification sur la tablette."""
    date = lire_date(brut.get("date")) if isinstance(brut, dict) else None
    if date is None or modifiee is None or re.search(rf"\b{date.year}\b|[/.-]{date.year % 100:02d}\b", texte):
        return brut
    if modifiee.tzinfo is None:
        modifiee = modifiee.replace(tzinfo=timezone.utc)
    candidates = []
    for annee in (modifiee.year - 1, modifiee.year, modifiee.year + 1):
        try:
            candidates.append(date.replace(year=annee))
        except ValueError:   # 29 février
            continue
    if not candidates:
        return {**brut, "date": None}
    juste = min(candidates, key=lambda d: abs(d - modifiee))
    nom = brut.get("nom")
    return {**brut, "date": juste.strftime("%Y-%m-%d"),
            "nom": re.sub(rf"(?<!\d){date.year}(?!\d)", str(juste.year), nom) if isinstance(nom, str) else nom}


def lire_tags(valeur: object) -> list[str]:
    """Tags courts, sans doublon (casse et accents ignorés), au plus `TAGS_MAX`."""
    if not isinstance(valeur, list):
        return []
    tags: list[str] = []
    vus: set[str] = set()
    for v in valeur:
        t = _texte(v, TAG_LONGUEUR_MAX) if isinstance(v, str) else None
        if not t or _cle(t) in vus:
            continue
        vus.add(_cle(t))
        tags.append(t)
        if len(tags) >= TAGS_MAX:
            break
    return tags


NOM_LONGUEUR_MAX = 80
NOM_LONGUEUR_MIN = 3
_EXTENSIONS_RECOPIEES = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".docx")


def nom_propose(valeur: object, nom_origine: str) -> str | None:
    """
    Nom écrit par l'IA → nom de fichier sûr, avec l'extension du fichier d'origine ; None s'il est
    vide ou trop court. `2026-11-12_EDF_facture électricité` → `2026-11-12_EDF_facture-electricite.pdf`.
    Jamais de `/`, `..` ni caractère spécial : seuls `[A-Za-z0-9_-]` restent.
    """
    t = _texte(valeur, 300)
    if not t:
        return None
    for ext in _EXTENSIONS_RECOPIEES:   # l'IA ajoute parfois l'extension malgré la consigne
        if t.lower().endswith(ext):
            t = t[: -len(ext)]
            break
    t = _ascii(t)
    t = re.sub(r"[^A-Za-z0-9_-]+", "-", t)
    t = re.sub(r"-{2,}", "-", re.sub(r"_{2,}", "_", t)).strip("-_")[:NOM_LONGUEUR_MAX].strip("-_")
    if len(t) < NOM_LONGUEUR_MIN:
        return None
    ext = os.path.splitext(scan_service.nom_sur(nom_origine))[1].lower() or ".pdf"
    return t + ext


def _ascii(t: str) -> str:
    """Accents retirés, casse GARDÉE (`EDF` reste `EDF`)."""
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


def lire_confiance(valeur: object) -> float:
    try:
        return round(max(0.0, min(1.0, float(valeur))), 2)   # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


# ─── Ce qu'on montre à l'IA (pur) ──────────────────────────────────────────────────────

def profils_actifs(profils: list[ScanProfil]) -> list[ScanProfil]:
    return sorted((p for p in profils if p.actif), key=lambda p: (p.position or 0, p.nom or ""))


def profils_visibles(profils: list[ScanProfil], utilisateur_id) -> list[ScanProfil]:
    """Profils actifs qu'une personne peut se voir proposer : les partagés + les siens. Sans
    utilisateur (scan arrivé seul, personne ne l'a encore ouvert) : les partagés seulement."""
    uid = str(utilisateur_id) if utilisateur_id else None
    return [p for p in profils_actifs(profils)
            if p.proprietaire_id is None or (uid is not None and str(p.proprietaire_id) == uid)]


def texte_profils(profils: list[ScanProfil]) -> str:
    """`- Facture — facture, edf, échéance` : une ligne par profil actif."""
    lignes = []
    for p in profils_actifs(profils):
        mots = ", ".join(m.strip() for m in (p.mots_cles or []) if isinstance(m, str) and m.strip())
        lignes.append(f"- {p.nom}" + (f" — {mots}" if mots else ""))
    return "\n".join(lignes) or "(aucun profil)"


def texte_destinations(profils: list[ScanProfil], destinations: dict[str, list[str]]) -> str:
    """Les dossiers autorisés, groupés par profil, dans l'ordre de la liste fermée."""
    blocs = []
    for p in profils_actifs(profils):
        chemins = destinations.get(str(p.id)) or []
        if chemins:
            blocs.append(f"[{p.nom}]\n" + "\n".join(f"- {c}" for c in chemins))
    return "\n".join(blocs) or "(aucun dossier)"


# ─── Validation de la réponse (pur) ────────────────────────────────────────────────────

def _chemin_demande(valeur: object) -> str | None:
    """Le chemin seul : le modèle recopie parfois la puce, ou une explication après le chemin."""
    t = _texte(valeur, 500)
    if not t:
        return None
    return t.lstrip("-• ").split(" — ")[0].split(" : ")[0].strip() or None


def valider_proposition(brut: dict | None, profils: list[ScanProfil], destinations: dict[str, list[str]], *,
                        nom_origine: str, maintenant: datetime | None = None) -> dict | None:
    """
    Réponse de l'IA (déjà lue en JSON) → proposition sûre, ou None si elle ne dit rien d'utile.

    `destinations` : `{profil_id: [dossier du profil, sous-dossiers…]}`, la liste fermée montrée à
    l'IA (le 1er chemin est le dossier du profil). Une destination hors de la liste DE CE PROFIL est
    rejetée : on garde le dossier du profil et on le signale (`destination_rejetee`).
    """
    if not isinstance(brut, dict):
        return None
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    date_doc = lire_date(brut.get("date"), maintenant=maintenant)
    reconnaissance = {
        "type": _texte(brut.get("type")),
        "emetteur": _texte(brut.get("emetteur")),
        "objet": _texte(brut.get("objet")),
        "date": date_doc.strftime("%Y-%m-%d") if date_doc else None,
    }

    actifs = {_cle(p.nom): p for p in profils_actifs(profils)}
    profil = actifs.get(_cle(_texte(brut.get("profil"))))

    destination: str | None = None
    destination_rejetee: str | None = None
    nom = nom_propose(brut.get("nom"), nom_origine)
    nom_par = "ia" if nom else None
    if profil is not None:
        autorises = destinations.get(str(profil.id)) or []
        par_cle = {_cle(c): c for c in autorises}
        demandee = _chemin_demande(brut.get("destination"))
        destination = par_cle.get(_cle(demandee)) if demandee else None
        if destination is None:
            if demandee:
                destination_rejetee = demandee[:200]
            destination = autorises[0] if autorises else None
        if nom is None:   # l'IA n'a pas donné de nom utilisable : gabarit du profil
            nom = scan_service.formater_nom(
                profil.modele_nom, profil_nom=profil.nom, nom_origine=nom_origine, quand=date_doc or maintenant,
                extras={k: reconnaissance[k] for k in ("emetteur", "type", "objet")})
            nom_par = "gabarit"

    nouveau_profil = None
    if profil is None and isinstance(brut.get("nouveau_profil"), dict):
        np_nom = _texte(brut["nouveau_profil"].get("nom"), 60)
        np_dest = _texte(brut["nouveau_profil"].get("destination"), 200)
        if np_nom and _cle(np_nom) not in actifs:
            # Une suggestion à montrer, jamais un chemin suivi ; une remontée de dossier est retirée.
            if np_dest and ".." in np_dest.replace("\\", "/").split("/"):
                np_dest = None
            nouveau_profil = {"nom": np_nom, "destination": np_dest}

    if profil is None and nouveau_profil is None and nom is None and not any(reconnaissance.values()):
        return None   # ni profil, ni nom, ni suggestion, ni reconnaissance : rien à montrer
    return {
        "reconnaissance": reconnaissance,
        "profil_id": str(profil.id) if profil else None,
        "profil_nom": profil.nom if profil else None,
        "destination": destination,
        "destination_rejetee": destination_rejetee,
        "nom": nom,
        "nom_par": nom_par,   # « ia » | « gabarit » | None
        "tags": lire_tags(brut.get("tags")),
        "nouveau_profil": nouveau_profil,
        # Sans profil, rien n'est rangeable : la confiance ne doit pas faire passer la carte pour « sûre ».
        "confiance": lire_confiance(brut.get("confiance")) if profil else 0.0,
        "raison": _texte(brut.get("raison"), RAISON_LONGUEUR_MAX) or "",
    }


# ─── Liste fermée des dossiers (I/O bornée) ────────────────────────────────────────────

_CACHE: dict[str, tuple[float, list[str]]] = {}


def vider_cache() -> None:
    _CACHE.clear()


def _dossier_ignore(nom: str) -> bool:
    """Dossiers système ou cachés : `.x`, `@eaDir`, `#recycle`, `$RECYCLE.BIN`, `~tmp`."""
    return not nom or nom[0] in ".@#$~"


async def lister_reel(db) -> Lister:
    """Le `Lister` de production : SMB (identifiants de la source déclarée pour l'hôte) ou local
    (sous la racine documents seulement). Hôte sans source ou dossier absent → liste vide."""
    from services import smb_service

    async def lister(chemin: str) -> list[str]:
        smb = scan_service.parse_smb(chemin)
        if smb:
            hote, partage, rel = smb
            creds = await scan_service.creds_smb(db, hote, partage)
            if creds is None:
                return []
            entrees = await smb_service.browse(hote, partage, rel, *creds)
            return [e["nom"] for e in entrees if e.get("dossier")]
        if not scan_service.local_autorise(chemin) or not os.path.isdir(chemin):
            return []
        return [e.name for e in os.scandir(chemin) if e.is_dir()]

    return lister


async def _sous_dossiers(base: str, lister: Lister, budget: int) -> list[str]:
    """Sous-dossiers de `base`, en largeur d'abord, jusqu'à `PROFONDEUR_MAX` niveaux et `budget` chemins."""
    trouves: list[str] = []
    niveau = [base]
    for _ in range(PROFONDEUR_MAX):
        suivant: list[str] = []
        for parent in niveau:
            try:
                noms = await asyncio.wait_for(lister(parent), DELAI_LISTAGE_S)
            except Exception as e:  # noqa: BLE001 — NAS muet, dossier pas encore créé : on fait sans
                log.info("Sous-dossiers illisibles — liste réduite", dossier=parent, erreur=str(e) or type(e).__name__)
                continue
            for nom in sorted(noms, key=_cle):   # « Énergie » avant « Téléphone » (accents ignorés)
                if _dossier_ignore(nom):
                    continue
                chemin = f"{parent.rstrip('/')}/{nom}"
                trouves.append(chemin)
                suivant.append(chemin)
                if len(trouves) >= budget:
                    return trouves
        niveau = suivant
    return trouves


async def destinations_candidates(profils: list[ScanProfil], lister: Lister, *,
                                  maintenant: datetime | None = None,
                                  utilisateur: str | None = None) -> dict[str, list[str]]:
    """
    `{profil_id: [dossier du profil, sous-dossiers réels…]}` pour chaque profil actif. Le dossier du
    profil est TOUJOURS en tête, même s'il n'existe pas encore (`{annee}` d'une nouvelle année) :
    `ranger` le crée. Gardé `CACHE_TTL_S` secondes par dossier : une boîte de 20 scans ne relit pas
    20 fois le NAS. `utilisateur` : compte DSM pour `{utilisateur}` ; absent, ces profils sont omis.
    """
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    resultat: dict[str, list[str]] = {}
    for p in profils_actifs(profils):
        try:
            base = scan_service.resoudre_destination(p.destination, maintenant, utilisateur=utilisateur)
        except ValueError:
            continue   # remontée de dossier, ou `{utilisateur}` sans personne : pas proposable
        if not base:
            continue
        en_cache = _CACHE.get(base)
        if en_cache and time.monotonic() - en_cache[0] < CACHE_TTL_S:
            sous = en_cache[1]
        else:
            sous = await _sous_dossiers(base, lister, DOSSIERS_PAR_PROFIL_MAX - 1)
            _CACHE[base] = (time.monotonic(), sous)
        resultat[str(p.id)] = [base, *sous]
    return resultat


# ─── Calcul par l'IA LOCALE (plan scans, phase 5.2) ────────────────────────────────────

#: Types de tâches : à l'arrivée d'un scan (lot) et à l'ouverture de la boîte (l'utilisateur attend).
TYPE_LOT = "scan_proposition"
TYPE_DIRECT = "scan_proposition_direct"
TYPES = (TYPE_LOT, TYPE_DIRECT)
TEXTE_PLAFOND = 12_000        # caractères d'OCR au plus, avant le budget du contexte
TOKENS_REPONSE = 400
CLE_PROMPT = "scan.rangement"
USAGE_MODELE = "classement_plan"   # même usage que le plan de classement du Rangement : aucun réglage neuf

#: Appel du modèle : (prompt, modèle) → texte brut. Injectable (tests sans Ollama).
AppelIA = Callable[[str, str], Awaitable[str]]


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, format="json", num_predict=TOKENS_REPONSE)


def texte_indices(indice: dict | None) -> str:
    """Ce que les mots-clés des profils ont déjà trouvé, donné à l'IA comme indice (jamais imposé)."""
    if not indice:
        return ""
    return (f"Indice (mots-clés des profils) : le profil « {indice['nom']} » correspond "
            f"({', '.join(indice.get('raisons') or [])}).\n\n")


def texte_metadonnees(meta) -> str:
    if meta is None:
        return "(pas encore d'analyse)"
    lignes = [f"- catégorie : {meta.categorie}" if meta.categorie else "",
              f"- sous-catégorie : {meta.sous_categorie}" if meta.sous_categorie else "",
              f"- tags : {', '.join(meta.tags)}" if meta.tags else "",
              f"- résumé : {(meta.resume or '')[:400]}" if meta.resume else ""]
    return "\n".join(x for x in lignes if x) or "(analyse vide)"


def seuil_sure() -> float:
    """Réglage `scan_seuil_sure` (Paramètres), borné à [0, 1] ; illisible → 0,8."""
    from services import runtime_config
    try:
        return max(0.0, min(1.0, float(str(runtime_config.effective("scan_seuil_sure") or "0.8").replace(",", "."))))
    except ValueError:
        return 0.8


def est_sure(proposition: dict | None, seuil: float) -> bool:
    """Rangeable d'un clic groupé : un profil, un dossier, et une confiance au moins égale au seuil."""
    return bool(proposition and proposition.get("profil_id") and proposition.get("destination")
                and float(proposition.get("confiance") or 0) >= seuil)


async def calculer(db, scan, *, appel: AppelIA | None = None, lister: Lister | None = None,
                   maintenant: datetime | None = None, modele_geco: str | None = None) -> dict | None:
    """
    Proposition pour `scan`, POUR SON UTILISATEUR (`scan.utilisateur_id` ; aucun = profils partagés
    seulement), écrite dans `scan.proposition_ia["local"]` — ou `["geco"]` pour un second avis — (le
    commit reste à l'appelant). Renvoie la proposition, ou None si l'IA n'a rien dit d'utilisable
    (rien n'est écrit alors). Ne range RIEN.

    Par défaut LOCALE : un traitement de fond n'ouvre jamais `sortie_geco_autorisee`. Si l'usage
    `classement_plan` désigne un modèle GECO, on s'arrête avec un message clair plutôt que de buter
    sur le refus de `ollama_service`. `modele_geco` : second avis GECO, UNIQUEMENT depuis la route
    interactive qui a vérifié l'administrateur, le bouton et le consentement, et ouvert la sortie.
    """
    from sqlalchemy import select

    from models.document import Document
    from models.metadata import MetadonneeIA
    from services import prompts, runtime_config
    from services.ollama_service import est_geco
    from utils.contexte_ia import budget_documents
    from utils.json_ia import lire_objet

    if not scan.document_id:
        return None
    doc = await db.get(Document, scan.document_id)
    texte_ocr = (doc.texte_extrait or "").strip() if doc else ""
    if not texte_ocr:
        return None
    meta = (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))).scalar_one_or_none()
    maintenant = maintenant or datetime.now(tz=timezone.utc)

    if modele_geco is not None:
        if not est_geco(modele_geco):
            raise ValueError(f"« {modele_geco} » n'est pas un modèle GECO")
        modele, par = modele_geco, "geco"
    else:
        modele, par = runtime_config.model_for(USAGE_MODELE), "local"
        if est_geco(modele):
            raise RuntimeError("L'usage « classement_plan » désigne un modèle GECO : la proposition automatique "
                               "d'un scan reste locale. Choisissez un modèle local pour cet usage.")

    tous = (await db.execute(select(ScanProfil))).scalars().all()
    visibles = profils_visibles(list(tous), scan.utilisateur_id)
    compte = await scan_service.identifiant_utilisateur(db, scan.utilisateur_id)
    destinations = await destinations_candidates(visibles, lister or await lister_reel(db),
                                                 maintenant=maintenant, utilisateur=compte)
    proposables = [p for p in visibles if str(p.id) in destinations]
    indice = scan_service.proposer_profil(
        proposables, categorie=meta.categorie if meta else None, sous_categorie=meta.sous_categorie if meta else None,
        tags=meta.tags if meta else None, nom=doc.nom, texte=texte_ocr)

    exemples = texte_exemples(await corrections_recentes(db, scan, proposables))
    variables = {"profils": texte_profils(proposables), "destinations": texte_destinations(proposables, destinations),
                 "indices": texte_indices(indice), "exemples": exemples, "metadonnees": texte_metadonnees(meta)}
    fixe = prompts.rendre(CLE_PROMPT, texte="", **variables)
    budget = budget_documents(TEXTE_PLAFOND, tokens_reponse=TOKENS_REPONSE, texte_fixe=fixe, modele=modele)
    prompt = prompts.rendre_cadre(CLE_PROMPT, texte=texte_ocr[:budget], **variables)
    if par == "geco":
        from services.modeles_externes import exiger_taille
        exiger_taille(len(prompt.encode("utf-8")))   # 413 AVANT l'envoi, plafond de l'AIGUILLEUR

    brut = lire_objet(await (appel or _appel_ollama)(prompt, modele), strict=False)
    if scan.origine == "remarkable":
        brut = annee_de_la_note(brut, texte_ocr, doc.date_modification_fichier)
    prop = valider_proposition(brut, proposables, destinations, nom_origine=doc.nom, maintenant=maintenant)
    if prop is None:
        log.info("Scan — l'IA n'a rien proposé d'utilisable", scan=str(scan.id), modele=modele, par=par)
        return None
    prop.update({
        "par": par, "modele": intentions.modele_repondu(modele), "version_prompt": prompts.version_servie(CLE_PROMPT),
        "cree_le": maintenant.isoformat(),
        "pour_utilisateur_id": str(scan.utilisateur_id) if scan.utilisateur_id else None,
        "mots_cles": {"profil_id": indice["profil_id"], "nom": indice["nom"]} if indice else None,
        "accord_mots_cles": bool(indice and prop.get("profil_id") and indice["profil_id"] == prop["profil_id"]),
    })
    # Nouveau dict : SQLAlchemy ne voit pas une mutation EN PLACE d'une colonne JSONB.
    scan.proposition_ia = {**(scan.proposition_ia or {}), par: prop}
    log.info("Scan — proposition de l'IA", par=par, scan=str(scan.id), profil=prop.get("profil_nom"),
             confiance=prop.get("confiance"), nom=prop.get("nom"), modele=modele)
    return prop


# ─── Second avis GECO (plan scans, phase 5.3) ──────────────────────────────────────────

def est_sensible(meta) -> bool:
    """Scan de santé, ou d'une confidentialité autre que « normal » : GECO seulement avec consentement."""
    if meta is None:
        return False
    categorie = scan_service._normaliser(meta.categorie or "")
    confidentialite = (meta.niveau_confidentialite or "normal").strip().lower()
    return categorie.startswith("sante") or confidentialite not in ("", "normal")


AVERTISSEMENT_SENSIBLE = (
    "Ce scan est classé {quoi}. Le demander à GECO envoie son texte (OCR, jusqu'à {nb} caractères) hors de "
    "votre réseau, vers l'IA externe GECO. Rien n'est envoyé sans votre accord explicite, et cet accord "
    "est inscrit au journal d'activité.")


def avertissement(meta, nb_caracteres: int) -> str:
    quoi = "« santé »" if scan_service._normaliser((meta.categorie if meta else "") or "").startswith("sante") \
        else f"« {(meta.niveau_confidentialite if meta else '') or 'confidentiel'} »"
    return AVERTISSEMENT_SENSIBLE.format(quoi=quoi, nb=nb_caracteres)


# ─── Apprendre des corrections (plan scans, phase 5.5) ─────────────────────────────────

EXEMPLES_MAX = 5


def _meme_chemin(a: str | None, b: str | None) -> bool:
    return _cle(a) == _cle(b)


def noter_correction(proposition: dict | None, *, profil_id: str, profil_nom: str, dossier: str,
                     nom: str | None, maintenant: datetime | None = None) -> dict | None:
    """
    L'utilisateur a-t-il rangé AUTREMENT que l'IA ne proposait (profil, dossier ou nom) ? Rend la
    correction à garder sur le scan, ou None (pas de proposition, ou proposition suivie). PURE.
    `dossier` : le dossier où le scan part réellement ; `nom` : le nom choisi (None = celui proposé).
    """
    if not proposition:
        return None
    nom_choisi = (nom or "").strip() or proposition.get("nom")
    change = (profil_id != proposition.get("profil_id")
              or not _meme_chemin(dossier, proposition.get("destination"))
              or (nom_choisi or "") != (proposition.get("nom") or ""))
    if not change:
        return None
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    return {
        "le": maintenant.isoformat(),
        "reconnaissance": proposition.get("reconnaissance") or {},
        "ia": {"profil_nom": proposition.get("profil_nom"), "destination": proposition.get("destination"),
               "nom": proposition.get("nom")},
        "choix": {"profil_id": profil_id, "profil_nom": profil_nom, "dossier": dossier, "nom": nom_choisi},
    }


def texte_exemples(corrections: list[dict]) -> str:
    """Les dernières corrections, en exemples à suivre pour des scans semblables. Vide = rien. PURE."""
    lignes = []
    for c in corrections[:EXEMPLES_MAX]:
        r = c.get("reconnaissance") or {}
        quoi = " · ".join(x for x in (r.get("type"), r.get("emetteur"), r.get("objet")) if x) or "un scan"
        ia, choix = c.get("ia") or {}, c.get("choix") or {}
        avant = f"l'IA proposait « {ia.get('destination')} »" if ia.get("destination") else "l'IA ne proposait pas de dossier"
        ligne = f"- {quoi} : {avant} ; l'utilisateur a rangé dans « {choix.get('dossier')} » (profil {choix.get('profil_nom')})"
        if choix.get("nom") and choix.get("nom") != ia.get("nom"):
            ligne += f", sous le nom « {choix.get('nom')} »"
        lignes.append(ligne)
    if not lignes:
        return ""
    return ("Corrections récentes de l'utilisateur : pour un document semblable, fais comme lui.\n"
            + "\n".join(lignes) + "\n\n")


async def corrections_recentes(db, scan, proposables: list[ScanProfil]) -> list[dict]:
    """
    Dernières corrections du MÊME utilisateur que `scan` (aucun = scans sans utilisateur), limitées aux
    profils qu'on montre à l'IA pour lui : une correction ne fait jamais connaître un profil privé
    d'un autre, ni les papiers d'une autre personne.
    """
    from sqlalchemy import select

    from models.scan import Scan
    q = select(Scan.correction_ia).where(Scan.correction_ia.is_not(None), Scan.id != scan.id)
    q = q.where(Scan.utilisateur_id == scan.utilisateur_id) if scan.utilisateur_id else q.where(Scan.utilisateur_id.is_(None))
    lignes = (await db.execute(q.order_by(Scan.updated_at.desc()).limit(50))).scalars().all()
    permis = {str(p.id) for p in proposables}
    retenues = [c for c in lignes if isinstance(c, dict) and (c.get("choix") or {}).get("profil_id") in permis]
    return retenues[:EXEMPLES_MAX]


def a_jour_pour(scan) -> bool:
    """La proposition locale vaut-elle pour l'utilisateur ACTUEL du scan ?"""
    loc = (scan.proposition_ia or {}).get("local")
    if not loc:
        return False
    return loc.get("pour_utilisateur_id") == (str(scan.utilisateur_id) if scan.utilisateur_id else None)


async def deja_en_file(db, scan_id: str) -> bool:
    """Une proposition est-elle déjà en file ou en cours pour ce scan ? (pas de tâche en double)"""
    from sqlalchemy import select

    from models.job import Job
    rows = (await db.execute(select(Job.parametres).where(Job.type.in_(TYPES),
                                                          Job.statut.in_(("pending", "running"))))).scalars().all()
    return any((p or {}).get("scan_id") == scan_id for p in rows)


async def demander(db, scan, *, direct: bool = False) -> str | None:
    """Met une proposition en file pour `scan` si aucune n'y est déjà ; renvoie l'id de la tâche."""
    from services import job_worker
    sid = str(scan.id)
    if await deja_en_file(db, sid):
        return None
    return await job_worker.enqueue(db, TYPE_DIRECT if direct else TYPE_LOT, {"scan_id": sid, "cible": sid})
