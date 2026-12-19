"""
Routeur Système — état des services (voyants, AIGUILLEUR, antivirus) et test de connexion par service.

Découpé de routers/system.py (plan cohérence-structure, étape 14, lot C) : chemins inchangés.
Le cache AIGUILLEUR reste une variable de module, par processus (comme avant).
"""

import asyncio
from collections.abc import Awaitable, Callable

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from services import modeles_externes, runtime_config
from services.ollama_service import OllamaService, entetes_projet
from services.reglages_systeme import ConfigUpdate
from services.tika_service import TikaService


log = get_logger(__name__)
settings = get_settings()
router = APIRouter()


# ─── Statut des services (sous /api → fiable derrière le proxy) ───────────────

async def _etat_service(url: str, path: str = "", headers: dict[str, str] | None = None) -> str:
    """3 états : 'ok' (répond <400) · 'busy' (joignable mais lent = occupé) · 'down' (injoignable)."""
    import httpx
    if not url:
        return "down"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0),
                                     headers=headers) as c:
            r = await c.get(url.rstrip("/") + path)
            return "ok" if r.status_code < 400 else "busy"
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return "down"        # injoignable = PC éteint / pare-feu / DNS
    except httpx.TimeoutException:
        return "busy"        # connecté mais lent = occupé (ex. Ollama charge un modèle)
    except Exception:  # noqa: BLE001
        return "down"


# ─── Voyant d'Ollama lu chez la passerelle AIGUILLEUR ────────────────────────
#
# `GET {aiguilleur_url}/status` répond en ~10 ms depuis la sonde INTERNE de la passerelle (toutes
# les 20 s) : il n'appelle pas Ollama, et reste juste quand PC-GAME est éteint — au lieu d'attendre
# nos 3 s de délai. Contrat fourni par l'AIGUILLEUR le 29/09/2026 ; ses quatre règles, chacune née
# d'une erreur réelle chez un client :
#   1. lire `etat`, JAMAIS `disponible` (null se lit « absent » autant qu'« inconnu ») ;
#   2. un mot d'`etat` inconnu ne fait pas basculer au rouge (une version future peut en ajouter) ;
#   3. `perime: true` vaut « inconnu », quel que soit le reste ;
#   4. si l'appel échoue, c'est la passerelle ou le réseau qui manque, pas l'IA → gris, pas rouge.

AIGUILLEUR_CACHE_S = 10.0          # sa sonde ne tourne que toutes les 20 s : rien à perdre


_cache_aiguilleur: dict[str, tuple[float, str, str | None]] = {}


_ETATS_AIGUILLEUR = {"disponible": "ok", "indisponible": "down"}


async def _lire_status_aiguilleur(url: str) -> dict | None:
    """Corps de `/status`, ou None si la passerelle ne répond pas (proprement)."""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.0), headers=entetes_projet()) as c:
            r = await c.get(url.rstrip("/") + "/status")
        corps = r.json() if r.status_code == 200 else None
        return corps if isinstance(corps, dict) else None
    except Exception:  # noqa: BLE001 — réseau, JSON invalide : même verdict, « inconnu »
        return None


async def _etat_aiguilleur(url: str) -> tuple[str, str | None]:
    """(état 'ok' | 'down' | 'inconnu', libellé affichable) — mis en cache 10 s par processus."""
    maintenant = asyncio.get_running_loop().time()
    en_cache = _cache_aiguilleur.get(url)
    if en_cache and maintenant - en_cache[0] < AIGUILLEUR_CACHE_S:
        return en_cache[1], en_cache[2]
    corps = await _lire_status_aiguilleur(url)
    if corps is None:
        etat, libelle = "inconnu", "Passerelle IA injoignable — état de l'IA inconnu"
    elif corps.get("perime") is True:
        etat, libelle = "inconnu", "Mesure de la passerelle trop ancienne — état de l'IA inconnu"
    else:
        etat = _ETATS_AIGUILLEUR.get(corps.get("etat"), "inconnu")
        libelle = corps.get("libelle") if isinstance(corps.get("libelle"), str) else None
    _cache_aiguilleur[url] = (maintenant, etat, libelle)
    return etat, libelle


async def _sonde_ollama(ollama_url: str) -> dict:
    """Voyant d'Ollama : chez la passerelle si `aiguilleur_url` est réglé, sinon Ollama lui-même."""
    aiguilleur = (runtime_config.effective("aiguilleur_url") or "").strip()
    if aiguilleur:
        etat, libelle = await _etat_aiguilleur(aiguilleur)
        return {"etat": etat, "source": "aiguilleur", "libelle": libelle}
    return {"etat": await _etat_service(ollama_url, "/api/tags", headers=entetes_projet()),
            "source": "ollama"}


@router.get("/system/antivirus", tags=["Système"])
async def antivirus_tableau_de_bord(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Ce que l'antivirus a réellement examiné — et surtout ce qu'il n'a PAS examiné.

    Un tableau de bord antivirus qui n'affiche que « service : OK » ne dit rien d'utile : ce
    qui compte n'est pas que `clamd` réponde, c'est **combien de documents sont passés sans
    être regardés**. Trois populations, à ne jamais confondre :

    - **`sain`** — examiné, rien trouvé. Le seul état qui affirme quelque chose.
    - **`non_scanne`** — trop gros pour la limite `INSTREAM` de `clamd`, ou `clamd` muet au
      moment de l'indexation. Le document est indexé, **il n'a pas été examiné**.
    - **`inconnu` (NULL)** — indexé avant que Matothèque ne sache distinguer les deux cas
      (< v1.79.0). On ignore ce qui a été fait ; ce n'est ni un constat, ni une garantie.

    Les plus gros non examinés sont listés parce que c'est exactement là qu'était le défaut :
    la protection décroissait avec la taille du fichier.
    """

    from models.document import Document
    from services import clamav_service

    lignes = (await db.execute(
        select(Document.antivirus, func.count(), func.coalesce(func.sum(Document.taille_octets), 0))
        .group_by(Document.antivirus)
    )).all()

    repartition = {(etat or "inconnu"): {"documents": n, "octets": int(o)} for etat, n, o in lignes}
    total = sum(v["documents"] for v in repartition.values())

    # Aperçu NOMINATIF des états sur lesquels on peut agir. « sain » n'y figure pas : lister
    # 60 000 documents corrects n'apprend rien. Triés par taille décroissante — la limite de
    # ClamAV se franchit par le haut, donc les premiers sont les plus significatifs.
    apercus: dict[str, list[dict]] = {}
    for etat in (clamav_service.INFECTE, clamav_service.NON_SCANNE, clamav_service.DESACTIVE):
        lignes_etat = (await db.execute(
            select(Document.id, Document.nom, Document.chemin,
                   Document.taille_octets, Document.erreur)
            .where(Document.antivirus == etat)
            .order_by(Document.taille_octets.desc().nullslast())
            .limit(20)
        )).all()
        if lignes_etat:
            apercus[etat] = [
                {"id": str(i), "nom": nom, "chemin": chemin,
                 "taille_octets": t or 0, "detail": err}
                for i, nom, chemin, t, err in lignes_etat
            ]

    # Population qui ne PEUT PAS être scannée, quelle que soit sa fiche : au-delà de la
    # limite INSTREAM, clamd refuse. On la calcule sur la TAILLE, donc sans rien relire du
    # disque — c'est la seule réponse instantanée à « qu'est-ce qui m'échappe ? ».
    limite = settings.clamav_stream_max_mo * 1024 * 1024
    trop_gros, trop_gros_octets = (await db.execute(
        select(func.count(), func.coalesce(func.sum(Document.taille_octets), 0))
        .where(Document.taille_octets > limite)
    )).one()

    joignable = await clamav_service.check_health()
    return {
        "limite": {
            "octets": limite,
            "mo": settings.clamav_stream_max_mo,
            "documents_au_dessus": int(trop_gros),
            "octets_au_dessus": int(trop_gros_octets),
        },
        "service": {
            "actif": bool(settings.clamav_enabled and settings.clamav_host),
            "joignable": joignable,
            "adresse": f"{settings.clamav_host}:{settings.clamav_port}" if settings.clamav_host else None,
        },
        "total_documents": total,
        "repartition": repartition,
        "a_examiner": (repartition.get("non_scanne", {}).get("documents", 0)
                       + repartition.get("inconnu", {}).get("documents", 0)),
        # Par état : le nom des fichiers concernés. Pour un fichier infecté, `detail` porte
        # la signature relevée par ClamAV — c'est ce qui permet de décider quoi en faire.
        "apercus": apercus,
    }


SONDE_DELAI_MAX_S = 6.0            # plafond par sonde — loin sous les 30 s du client web


@router.get("/system/services", tags=["Système"])
async def services_status() -> dict:
    """
    Statut live des services externes (voyant 3 états : ok / busy / down).

    Les sondes partent EN MÊME TEMPS : la réponse attend la plus lente, pas leur somme.
    Enchaînées, elles coûtaient ~2,6 s en prod (Tika 36 ms, Ollama 441, ClamAV 111,
    BookStack 805, transcription 482 — mesures du 29/09/2026).
    """
    tika = TikaService()
    ollama = OllamaService()
    from services import clamav_service
    from services.bookstack_service import BookStackService
    from services import transcription_service
    clamav_url = f"{settings.clamav_host}:{settings.clamav_port}" if settings.clamav_host else "désactivé"
    bookstack = BookStackService()
    transcription_url = runtime_config.effective("transcription_url") or ""
    transcription_configure = transcription_service.is_enabled()

    async def _faux() -> bool:
        return False

    async def _borne(sonde, defaut):
        # Une sonde qui traîne ne doit condamner QU'ELLE : la réponse attend la plus lente, et
        # au-delà du délai du navigateur (30 s) l'interface affiche tous les voyants en rouge.
        try:
            return await asyncio.wait_for(sonde, SONDE_DELAI_MAX_S)
        except asyncio.TimeoutError:
            return defaut

    tika_ok, ollama_sonde, clamav_ok, bookstack_ok, transcription_ok = await asyncio.gather(
        _borne(tika.check_health(), False),
        _borne(_sonde_ollama(ollama.base_url), {"etat": "busy", "source": "delai"}),
        _borne(clamav_service.check_health(), False),
        _borne(bookstack.check_health() if bookstack.configured else _faux(), False),
        _borne(transcription_service.check_health() if transcription_configure else _faux(), False),
    )
    transcription = {"url": transcription_url, "configure": transcription_configure, "ok": transcription_ok}
    # IA locale absente mais demandes servies par IA GECO (bascule automatique ou bouton) : ce n'est
    # pas une panne pour l'utilisateur — état « geco » au lieu du rouge, si GECO répond vraiment.
    local_absent = ollama_sonde["etat"] == "down" or (transcription_configure and not transcription_ok)
    if local_absent and modeles_externes.destination_ia() == modeles_externes.DESTINATION_GECO \
            and await _borne(_geco_repond(), False):
        libelle = _libelle_geco()
        if ollama_sonde["etat"] == "down":
            ollama_sonde = {**ollama_sonde, "etat": "geco", "libelle": libelle}
        if transcription_configure and not transcription_ok \
                and runtime_config.effective("transcription_geco_modele").strip():
            transcription = {**transcription, "etat": "geco", "libelle": libelle}
    return {
        "tika":      {"url": tika.base_url,     "ok": tika_ok},
        "ollama":    {"url": ollama.base_url,   "ok": ollama_sonde["etat"] == "ok", **ollama_sonde},
        "clamav":    {"url": clamav_url,         "ok": clamav_ok},
        "bookstack": {"url": bookstack.base_url, "ok": bookstack_ok, "configure": bookstack.configured},
        "transcription": transcription,
    }


async def _geco_repond() -> bool:
    """GECO peut-il vraiment servir ? Liste joignable ET authentification active (sinon tout envoi est refusé)."""
    from services.ollama_service import authentification_en_base
    if not await authentification_en_base():
        return False
    etat, _ = await modeles_externes.lire_externes()
    return etat == modeles_externes.ETAT_DISPONIBLE


def _libelle_geco() -> str:
    """« PC-GAME arrêté — relayé par IA GECO depuis 14:05 » (bascule auto) ou « Relayé par IA GECO » (bouton)."""
    from services import bascule_geco
    if modeles_externes.motif_destination() == "auto":
        heure = bascule_geco.heure_locale(bascule_geco.depuis())
        return "PC-GAME arrêté — relayé par IA GECO" + (f" depuis {heure}" if heure else "")
    return "IA locale injoignable — relayé par IA GECO (bouton de l'en-tête)"


# ─── Test de connexion par service ────────────────────────────────────────────

async def _tester_tika(overrides: dict) -> dict:
    """Test de connexion « tika » (corps repris de l'ancien `test_service`)."""
    url = overrides.get("tika_url") or runtime_config.effective("tika_url")
    ok = await TikaService(base_url=url).check_health()
    return {"service": "tika", "url": url, "ok": ok}


async def _tester_ollama(overrides: dict) -> dict:
    """Test de connexion « ollama » (corps repris de l'ancien `test_service`)."""
    url = overrides.get("ollama_url") or runtime_config.effective("ollama_url")
    ok = await OllamaService(base_url=url).check_health()
    return {"service": "ollama", "url": url, "ok": ok}


async def _tester_ollama_direct(overrides: dict) -> dict:
    """Test de connexion « ollama_direct » (corps repris de l'ancien `test_service`)."""
    # Testé avec `/api/tags` comme l'autre : ce qu'on veut savoir, c'est qu'un Ollama répond
    # à cette adresse. Un vrai pull ne se teste pas — il téléchargerait plusieurs gigaoctets.
    url = overrides.get("ollama_direct_url") or runtime_config.effective("ollama_direct_url")
    ok = await OllamaService(base_url=url).check_health()
    return {"service": "ollama_direct", "url": url, "ok": ok}


async def _tester_aiguilleur(overrides: dict) -> dict:
    """Test de connexion « aiguilleur » (corps repris de l'ancien `test_service`)."""
    # « La passerelle répond-elle à /status ? » — pas « l'IA est-elle disponible ? » : une
    # passerelle joignable qui annonce Ollama éteint est un réglage CORRECT.
    url = (overrides.get("aiguilleur_url") or runtime_config.effective("aiguilleur_url") or "").strip()
    if not url:
        return {"service": "aiguilleur", "url": "", "ok": False,
                "erreur": "aucune adresse — le voyant sonde Ollama directement"}
    corps = await _lire_status_aiguilleur(url)
    if corps is None:
        return {"service": "aiguilleur", "url": url, "ok": False,
                "erreur": f"pas de réponse valide de {url.rstrip('/')}/status"}
    return {"service": "aiguilleur", "url": url, "ok": True, "etat": corps.get("etat"),
            "libelle": corps.get("libelle")}


async def _tester_modeles_externes(overrides: dict) -> dict:
    """Test de connexion « modeles_externes » (corps repris de l'ancien `test_service`)."""
    # Liste des modèles GECO : on lit l'adresse SAISIE (sinon celle en base) et on dit combien de
    # modèles elle rend. Aucun document ni prompt n'y part : c'est une lecture de liste.
    url = (overrides.get("modeles_externes_url") or runtime_config.effective("modeles_externes_url") or "").strip()
    return {"service": "modeles_externes", "url": url, **(await modeles_externes.tester_liste(url))}


async def _tester_ha(overrides: dict) -> dict:
    """Test de connexion « ha » (corps repris de l'ancien `test_service`)."""
    # Home Assistant : le test doit partir du BACKEND, pas du navigateur. C'est le LXC qui
    # appellera HA au moment de diffuser — lui seul peut dire si l'adresse se résout et si
    # le jeton est accepté. Un « ça marche depuis mon poste » ne prouve rien ici.
    from services.crypto import decrypt, is_encrypted

    url = (overrides.get("ha_url") or runtime_config.effective("ha_url") or "").strip().rstrip("/")
    jeton = overrides.get("ha_token") or ""
    if not jeton:
        # Rien de saisi → on teste le jeton déjà enregistré (chiffré en base).
        jeton = decrypt(runtime_config.effective("ha_token") or "")
    elif is_encrypted(jeton):
        jeton = decrypt(jeton)
    if not url or not jeton:
        manque = "URL" if not url else "jeton"
        log.warning("Test Home Assistant impossible", cause=f"{manque} manquant")
        return {"service": "ha", "url": url, "ok": False,
                "erreur": f"{manque} manquant"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{url}/api/", headers={"Authorization": f"Bearer {jeton}"})
        if resp.status_code == 401:
            # Distinguer « adresse joignable mais jeton refusé » de « adresse injoignable » :
            # ce ne sont pas les mêmes réglages à corriger.
            erreur = "jeton refusé (401) — vérifie qu'il vient bien du bon utilisateur"
            log.warning("Test Home Assistant ÉCHOUÉ", url=url, statut=401, cause=erreur)
            return {"service": "ha", "url": url, "ok": False, "erreur": erreur}
        ok = resp.status_code == 200
        if ok:
            log.info("Test Home Assistant OK", url=url)
        else:
            log.warning("Test Home Assistant ÉCHOUÉ", url=url, statut=resp.status_code)
        return {"service": "ha", "url": url, "ok": ok,
                "erreur": None if ok else f"HTTP {resp.status_code}"}
    except Exception as e:  # noqa: BLE001
        # `str(e)` ne porte que l'adresse et la cause réseau — jamais le jeton, qui vit
        # dans l'en-tête et non dans l'exception.
        log.warning("Test Home Assistant INJOIGNABLE", url=url, erreur=str(e))
        return {"service": "ha", "url": url, "ok": False, "erreur": f"injoignable : {e}"}


async def _tester_plex(overrides: dict) -> dict:
    """Test de connexion « plex » (corps repris de l'ancien `test_service`)."""
    # Comme pour Home Assistant : le test part du SERVEUR, celui qui interrogera Plex.
    from services.crypto import decrypt, is_encrypted

    url = (overrides.get("plex_url") or runtime_config.effective("plex_url") or "").strip().rstrip("/")
    jeton = overrides.get("plex_token") or ""
    if not jeton:
        jeton = decrypt(runtime_config.effective("plex_token") or "")
    elif is_encrypted(jeton):
        jeton = decrypt(jeton)
    jeton = jeton.strip()   # collé avec un espace : httpx refuserait l'en-tête (LocalProtocolError)
    if not url or not jeton:
        return {"service": "plex", "url": url, "ok": False, "erreur": f"{'URL' if not url else 'jeton'} manquant"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{url}/library/sections",
                                    headers={"X-Plex-Token": jeton, "Accept": "application/json"})
        if resp.status_code == 401:
            return {"service": "plex", "url": url, "ok": False, "erreur": "jeton refusé (401)"}
        ok = resp.status_code == 200
        series = 0
        if ok:
            series = sum(1 for d in (resp.json().get("MediaContainer") or {}).get("Directory") or []
                         if d.get("type") == "show")
        return {"service": "plex", "url": url, "ok": ok,
                "erreur": None if ok else f"HTTP {resp.status_code}",
                "detail": f"{series} bibliothèque(s) de séries" if ok else None}
    except Exception as e:  # noqa: BLE001 — l'exception ne porte jamais le jeton (il est dans l'en-tête)
        return {"service": "plex", "url": url, "ok": False, "erreur": f"injoignable : {type(e).__name__}"}


async def _tester_transcription(overrides: dict) -> dict:
    """Test de connexion « transcription » (corps repris de l'ancien `test_service`)."""
    # Serveur de transcription (compatible OpenAI). Teste l'URL fournie (avant sauvegarde)
    # ou l'URL effective. Un simple GET /v1/models ou /health suffit à valider la joignabilité.
    url = (overrides.get("transcription_url") or runtime_config.effective("transcription_url") or "").strip().rstrip("/")
    if not url:
        return {"service": "transcription", "url": "", "ok": False, "erreur": "URL non configurée"}
    ok = False
    for chemin in ("/v1/models", "/health", "/"):
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{url}{chemin}")
            if resp.status_code < 500:
                ok = True
                break
        except Exception:  # noqa: BLE001
            continue
    return {"service": "transcription", "url": url, "ok": ok}


async def _tester_bookstack(overrides: dict) -> dict:
    """Test de connexion « bookstack » (corps repris de l'ancien `test_service`)."""
    from services.bookstack_service import BookStackService
    url = overrides.get("bookstack_url") or runtime_config.effective("bookstack_url")
    token_id = overrides.get("bookstack_token_id") or runtime_config.effective("bookstack_token_id")
    # Secret : si fourni dans le formulaire (et pas le masque), on teste celui-ci ;
    # sinon on retombe sur le secret stocké (déchiffré par le service).
    secret_override = overrides.get("bookstack_token_secret")
    if not secret_override or secret_override.strip() in ("", "••••••••"):
        secret_override = None
    bookstack = BookStackService(base_url=url, token_id=token_id, token_secret=secret_override)
    ok = await bookstack.check_health()
    return {"service": "bookstack", "url": url, "ok": ok, "configure": bookstack.configured}


async def _tester_huggingface(overrides: dict) -> dict:
    """Test de connexion « huggingface » (corps repris de l'ancien `test_service`)."""
    # ⚠️ Appel réseau vers huggingface.co (confirmé côté UI). N'envoie QUE le token.
    from services.crypto import decrypt, is_encrypted
    raw = overrides.get("huggingface_token")
    # Champ vide OU masqué (uniquement des puces •) → utiliser le token STOCKÉ (inchangé côté UI).
    r = (raw or "").strip()
    if not r or set(r) <= {"•", "●", "*"}:
        raw = runtime_config.effective("huggingface_token")
    if not raw:
        return {"service": "huggingface", "ok": False, "erreur": "Aucun token HuggingFace configuré"}
    # .strip() final : un token collé avec une espace / un retour à la ligne en trop
    # (fréquent au copier-coller) faisait échouer l'appel alors que le token est bon.
    token = (decrypt(raw) if is_encrypted(raw) else raw).strip()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://huggingface.co/api/whoami-v2",
                headers={"Authorization": f"Bearer {token}"},
            )
        if resp.status_code == 200:
            d = resp.json()
            return {"service": "huggingface", "ok": True,
                    "user": d.get("name") or d.get("fullname"), "type": d.get("type")}
        return {"service": "huggingface", "ok": False, "erreur": f"HTTP {resp.status_code} (token invalide ?)"}
    except Exception as exc:  # noqa: BLE001
        return {"service": "huggingface", "ok": False, "erreur": str(exc)}


_TESTEURS: dict[str, Callable[[dict], Awaitable[dict]]] = {
    "tika": _tester_tika,
    "ollama": _tester_ollama,
    "ollama_direct": _tester_ollama_direct,
    "aiguilleur": _tester_aiguilleur,
    "modeles_externes": _tester_modeles_externes,
    "ha": _tester_ha,
    "plex": _tester_plex,
    "transcription": _tester_transcription,
    "bookstack": _tester_bookstack,
    "huggingface": _tester_huggingface,
}


@router.post("/system/test/{service}", tags=["Système"])
async def test_service(service: str, body: ConfigUpdate | None = None) -> dict:
    """
    Teste la connexion à un service (tika | ollama | bookstack…).
    Si une URL est fournie dans le body, teste CELLE-CI (avant de sauvegarder) ;
    sinon teste l'URL effective courante.
    """
    testeur = _TESTEURS.get(service)
    if testeur is None:
        raise HTTPException(status_code=400, detail="Service inconnu (tika | ollama | bookstack | huggingface)")
    return await testeur(body.model_dump() if body else {})
