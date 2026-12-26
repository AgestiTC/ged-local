"""
Service Veille RSS — téléchargement et parsing de flux RSS/Atom
===============================================================
Parseur **sans dépendance** (xml.etree) couvrant les deux familles réelles :

  - **RSS 2.0** : `<rss><channel><item>` (+ RSS 1.0/RDF `<rdf:RDF><item>`) ;
  - **Atom**    : `<feed><entry>`.

On extrait par **nom local** de balise (en ignorant les espaces de noms), ce qui
absorbe les préfixes usuels (`dc:`, `content:`, `media:`…) sans code spécifique.

⚠️ **Sortie réseau** : `rafraichir_dossier` fait des requêtes HTTP SORTANTES. Elle
est appelée depuis un endpoint déclenché par l'utilisateur, ou par le relevé
automatique d'un dossier AUTORISÉ (`services/veille_auto.py`) — voir le bandeau du
modèle `models/flux_rss`. Chaque réponse est lue par morceaux et coupée au-delà d'un
plafond (`PLAFOND_VEILLE`) : un flux démesuré ou piégé ne remplit pas la mémoire.
"""

import asyncio
import html
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.flux_rss import FluxRss, VeilleItem
from services.destination_publique import crochet_requete, transport_garde

log = get_logger(__name__)

# En-tête « poli » : certains serveurs refusent un client sans User-Agent. On annonce aussi
# accepter du flux (content negotiation) + un cookie de consentement Google — YouTube renvoie
# sinon parfois un 404/consentement sur ses flux `videos.xml`.
_HEADERS = {
    "User-Agent": "Matotheque-Veille/1.0 (+local RSS reader)",
    "Accept": "application/atom+xml, application/rss+xml, application/xml;q=0.9, */*;q=0.8",
    "Cookie": "CONSENT=YES+1; SOCS=CAI",
}
# Statuts transitoires : on retente (YouTube 404 sporadiquement ses flux, serveurs surchargés en 5xx).
_STATUTS_RETRY = {404, 425, 429, 500, 502, 503, 504}
_MAX_ITEMS = 40          # plafond d'items conservés par fetch (les plus récents)
# Épisodes d'un podcast : on veut TOUT le catalogue. Ce plafond n'est qu'un garde-fou contre un flux
# aberrant — l'ancien, à 500, coupait en silence les plus anciens épisodes des émissions longues
# (Papatriarcat en compte 1 206). Une seule valeur pour l'écran d'un podcast et la relève d'un dossier.
MAX_EPISODES = 5000
_MAX_RESUME = 600        # troncature du résumé (on garde une phrase de présentation)
# Plafond de taille d'une réponse, lue PAR MORCEAUX et coupée au-delà (plan-veille-thematique, sécurité).
# 5 Mo pour la veille (40 articles au plus : un vrai flux pèse quelques centaines de Ko). Un CATALOGUE de
# podcast (max_items > _MAX_ITEMS) porte des milliers d'épisodes : garde-fou plus large, pour ne pas couper
# en silence les émissions longues (même leçon que MAX_EPISODES).
PLAFOND_VEILLE = 5 * 1024 * 1024
PLAFOND_CATALOGUE = 50 * 1024 * 1024
# Relevés en erreur d'affilée au-delà desquels le relevé AUTOMATIQUE laisse un flux en pause.
PAUSE_APRES = 10


class FluxTropVolumineux(Exception):
    """La réponse dépasse le plafond : lecture coupée, rien n'est gardé."""


def _local(tag: str) -> str:
    """Nom local d'une balise : « {http://…/Atom}entry » → « entry »."""
    return tag.rsplit("}", 1)[-1].lower()


def _find(el: ET.Element, nom: str) -> ET.Element | None:
    """Premier enfant (à un niveau) dont le nom local vaut `nom`."""
    for enfant in el:
        if _local(enfant.tag) == nom:
            return enfant
    return None


def _findall(el: ET.Element, nom: str) -> list[ET.Element]:
    return [enfant for enfant in el if _local(enfant.tag) == nom]


def _texte(el: ET.Element | None) -> str:
    return (el.text or "").strip() if el is not None and el.text else ""


def _titre_lisible(s: str) -> str:
    """
    Titre tel qu'on le lit : certains éditeurs encodent DEUX fois leurs entités (« n&amp;#x27;est »
    dans le flux), et le parseur XML n'en défait qu'une — il restait « n&#x27;est » à l'écran et
    dans l'index de recherche.
    """
    return html.unescape(s).strip() if "&" in s else s


def _sans_html(s: str) -> str | None:
    """Résumé lisible : balises retirées, espaces compactés, tronqué. None si vide."""
    if not s:
        return None
    txt = re.sub(r"<[^>]+>", " ", s)                       # retire le HTML
    txt = re.sub(r"&[a-zA-Z#0-9]+;", " ", txt)             # entités résiduelles
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt:
        return None
    return txt[:_MAX_RESUME].rstrip() + ("…" if len(txt) > _MAX_RESUME else "")


def _date(s: str) -> datetime | None:
    """Parse une date RSS (RFC 822) ou Atom (ISO 8601). None si illisible."""
    s = (s or "").strip()
    if not s:
        return None
    try:                                                   # Atom : ISO 8601
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:                                                   # RSS : RFC 822
        d = parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _lien_atom(entry: ET.Element) -> str | None:
    """Lien d'une entrée Atom : `<link rel="alternate">` de préférence, sinon le 1er href."""
    liens = _findall(entry, "link")
    for l in liens:
        if l.get("rel", "alternate") == "alternate" and l.get("href"):
            return l.get("href")
    for l in liens:
        if l.get("href"):
            return l.get("href")
    return None


def _enclosure(item: ET.Element) -> dict:
    """
    Média attaché à un item : `{audio_url, audio_type, audio_octets, duree}`.

    RSS 2.0 porte `<enclosure url type length>` ; Atom utilise `<link rel="enclosure">`.
    La durée vient de `<itunes:duration>`, en secondes ou en « hh:mm:ss » selon l'éditeur.
    Champs absents = dict vide : un flux d'articles n'a pas d'audio, ce n'est pas une erreur.
    """
    enc = _find(item, "enclosure")
    url = type_ = None
    octets = 0
    if enc is not None:
        url = enc.get("url")
        type_ = enc.get("type")
        try:
            octets = int(enc.get("length") or 0)
        except ValueError:
            octets = 0
    else:
        for lien in _findall(item, "link"):
            if lien.get("rel") == "enclosure" and lien.get("href"):
                url, type_ = lien.get("href"), lien.get("type")
                try:
                    octets = int(lien.get("length") or 0)
                except ValueError:
                    octets = 0
                break
    if not url:
        return {}

    # Durée : « 3600 », « 1:02:03 » ou « 45:12 ». On rend des secondes, ou None.
    brut = _texte(_find(item, "duration")).strip()
    duree = None
    if brut:
        try:
            morceaux = [int(x) for x in brut.split(":")]
            duree = morceaux[0] if len(morceaux) == 1 else                 sum(m * 60 ** i for i, m in enumerate(reversed(morceaux)))
        except ValueError:
            duree = None
    return {"audio_url": url, "audio_type": type_, "audio_octets": octets, "duree": duree}


def parse_feed(contenu: bytes, max_items: int = _MAX_ITEMS) -> tuple[str | None, list[dict]]:
    """
    Parse un flux brut → (titre du flux, liste d'items).
    Chaque item : {guid, titre, url, auteur, resume, date_pub}. `guid` toujours non vide
    (repli sur le lien puis le titre) pour que la dédup fonctionne même sans <guid>.

    `max_items` plafonne à 40 par défaut, ce qui convient à la veille : elle ne veut que les
    nouveautés. La liste des épisodes d'un podcast, elle, demande davantage — un flux porte
    tout le catalogue, et proposer « du plus ancien » sur les 40 derniers épisodes d'une
    émission qui en compte 210 donnerait un ordre juste sur un extrait faux.
    """
    root = ET.fromstring(contenu)          # peut lever ET.ParseError → géré par l'appelant
    racine = _local(root.tag)
    items: list[dict] = []

    if racine == "feed":                   # ─── Atom ───
        titre_flux = _texte(_find(root, "title")) or None
        for entry in _findall(root, "entry"):
            titre = _texte(_find(entry, "title"))
            lien = _lien_atom(entry)
            resume = _texte(_find(entry, "summary")) or _texte(_find(entry, "content"))
            auteur_el = _find(entry, "author")
            auteur = _texte(_find(auteur_el, "name")) if auteur_el is not None else ""
            date_s = _texte(_find(entry, "published")) or _texte(_find(entry, "updated"))
            guid = _texte(_find(entry, "id")) or lien or titre
            if titre or lien:
                items.append({
                    "guid": guid or titre, "titre": _titre_lisible(titre) or "(sans titre)", "url": lien,
                    "auteur": auteur or None, "resume": _sans_html(resume), "date_pub": _date(date_s),
                    **_enclosure(entry),
                })
    else:                                  # ─── RSS 2.0 / RDF ───
        channel = _find(root, "channel") or root
        titre_flux = _texte(_find(channel, "title")) or None
        # RSS 2.0 : les <item> sont dans <channel> ; RSS 1.0/RDF : au niveau racine.
        sources = _findall(channel, "item") or _findall(root, "item")
        for it in sources:
            titre = _texte(_find(it, "title"))
            lien = _texte(_find(it, "link"))
            resume = _texte(_find(it, "description")) or _texte(_find(it, "encoded"))
            auteur = _texte(_find(it, "creator")) or _texte(_find(it, "author"))
            date_s = _texte(_find(it, "pubdate")) or _texte(_find(it, "date"))
            guid = _texte(_find(it, "guid")) or lien or titre
            if titre or lien:
                items.append({
                    "guid": guid or titre, "titre": _titre_lisible(titre) or "(sans titre)", "url": lien or None,
                    "auteur": auteur or None, "resume": _sans_html(resume), "date_pub": _date(date_s),
                    **_enclosure(it),
                })

    # Les plus récents d'abord (date connue avant date inconnue), plafonné.
    items.sort(key=lambda i: i["date_pub"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return titre_flux, items[:max_items]


async def _lire_plafonne(resp: httpx.Response, plafond: int) -> bytes:
    """Corps de la réponse, lu par morceaux : coupé (exception) dès qu'il dépasse `plafond`."""
    annonce = resp.headers.get("content-length", "")
    if annonce.isdigit() and int(annonce) > plafond:
        raise FluxTropVolumineux(f"flux trop volumineux (plus de {plafond // (1024 * 1024)} Mo)")
    lu = bytearray()
    async for morceau in resp.aiter_bytes():
        lu.extend(morceau)
        if len(lu) > plafond:
            raise FluxTropVolumineux(f"flux trop volumineux (plus de {plafond // (1024 * 1024)} Mo)")
    return bytes(lu)


async def fetch_flux(url: str, max_items: int = _MAX_ITEMS,
                     _transport: httpx.AsyncBaseTransport | None = None,
                     plafond_octets: int | None = None) -> tuple[str | None, list[dict]]:
    """
    Télécharge et parse un flux. Lève une exception explicite en cas d'échec réseau/format.

    Retente jusqu'à 3 fois sur les statuts TRANSITOIRES (404/429/5xx) : les flux YouTube
    renvoient sporadiquement un 404 sans raison, et un simple nouvel essai passe.
    La réponse est lue par morceaux et coupée au-delà de `plafond_octets` (par défaut :
    5 Mo pour la veille, 50 Mo pour un catalogue de podcast).
    """
    plafond = plafond_octets or (PLAFOND_VEILLE if max_items <= _MAX_ITEMS else PLAFOND_CATALOGUE)
    # Garde SSRF : l'URL est libre — chaque requête (redirections comprises) doit viser une
    # adresse PUBLIQUE, jamais le LAN ni le backend lui-même (services/destination_publique).
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=8.0),
                                 follow_redirects=True, headers=_HEADERS,
                                 transport=_transport or transport_garde(),
                                 event_hooks={"request": [crochet_requete]}) as client:
        for tentative in range(3):
            async with client.stream("GET", url) as resp:
                if resp.status_code == 200:
                    return parse_feed(await _lire_plafonne(resp, plafond), max_items)
                if resp.status_code in _STATUTS_RETRY and tentative < 2:
                    await asyncio.sleep(0.8 * (tentative + 1))   # petit backoff
                    continue
                # Statut non-200 définitif → HTTPStatusError (état d'erreur du flux). Le corps n'est pas lu.
                resp.raise_for_status()
                return parse_feed(await _lire_plafonne(resp, plafond), max_items)   # 2xx autre que 200
    raise RuntimeError("flux injoignable")   # inatteignable : la 3ᵉ tentative rend ou lève


async def rafraichir_dossier(db: AsyncSession, dossier_id, *, origine: str = "manuel",
                             _transport: httpx.AsyncBaseTransport | None = None) -> dict:
    """
    Rafraîchit les flux actifs d'un dossier : sur action de l'utilisateur (`origine="manuel"`),
    ou par le relevé automatique (`origine="auto"`), qui SAUTE les flux en pause (plus de
    `PAUSE_APRES` erreurs de suite). Le manuel les retente tous : un succès relance le flux.
    Pour chaque flux : télécharge, parse, insère les items NOUVEAUX (dédup par guid).
    Robuste flux par flux : un flux en erreur n'interrompt pas les autres.

    Returns un récapitulatif : {nouveaux, flux: [{id, titre, url, nouveaux, etat}], en_pause}.
    """
    flux = (await db.execute(
        select(FluxRss).where(FluxRss.dossier_id == dossier_id, FluxRss.actif.is_(True))
    )).scalars().all()

    recap_flux: list[dict] = []
    total_nouveaux = 0
    en_pause = 0
    ids_nouveaux: list[uuid.UUID] = []   # pour prévenir les abonnés (services/veille_notifications.py)

    for f in flux:
        if origine == "auto" and (f.erreurs_suivies or 0) >= PAUSE_APRES:
            en_pause += 1
            continue
        etat = "ok"
        nouveaux = 0
        try:
            titre_flux, items = await fetch_flux(f.url, _transport=_transport)
            if titre_flux and not f.titre:
                f.titre = titre_flux[:300]
            # Guids déjà connus de CE flux (dédup sans lever d'IntegrityError).
            connus = set((await db.execute(
                select(VeilleItem.guid).where(VeilleItem.flux_id == f.id)
            )).scalars().all())
            for it in items:
                if it["guid"] in connus:
                    continue
                # Identifiant posé ICI : relire l'objet après le commit (async) n'est pas possible.
                item_id = uuid.uuid4()
                ids_nouveaux.append(item_id)
                db.add(VeilleItem(
                    id=item_id, flux_id=f.id, dossier_id=dossier_id, guid=it["guid"],
                    titre=it["titre"][:500], url=it["url"], auteur=it["auteur"],
                    resume=it["resume"], date_pub=it["date_pub"],
                ))
                connus.add(it["guid"])
                nouveaux += 1
        except httpx.HTTPStatusError as e:
            etat = f"erreur: HTTP {e.response.status_code}"
        except ET.ParseError:
            etat = "erreur: flux illisible (pas du RSS/Atom ?)"
        except FluxTropVolumineux as e:
            etat = f"erreur: {e}"
        except Exception as e:  # noqa: BLE001 — réseau/DNS/timeout : on borne l'échec au flux
            etat = f"erreur: {str(e) or type(e).__name__}"[:200]

        f.dernier_fetch = datetime.now(timezone.utc)
        f.dernier_etat = etat
        f.erreurs_suivies = 0 if etat == "ok" else (f.erreurs_suivies or 0) + 1
        if f.erreurs_suivies == PAUSE_APRES:
            log.warning("Veille : flux mis en pause pour le relevé automatique", flux=f.url,
                        erreurs=f.erreurs_suivies, etat=etat)
        total_nouveaux += nouveaux
        recap_flux.append({"id": str(f.id), "titre": f.titre, "url": f.url,
                           "nouveaux": nouveaux, "etat": etat})

    await db.commit()
    # Une ligne par relevé, dans les Journaux : quand, quel dossier, quels flux, quel état, combien de nouveaux.
    log.info("Veille relevée", origine=origine, dossier=str(dossier_id), flux=len(recap_flux),
             nouveaux=total_nouveaux, en_pause=en_pause,
             etats=[f"{r['url']} → {r['etat']} (+{r['nouveaux']})" for r in recap_flux])
    return {"nouveaux": total_nouveaux, "flux": recap_flux, "en_pause": en_pause,
            "ids_nouveaux": [str(i) for i in ids_nouveaux]}
