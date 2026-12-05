"""
Garde-fous de l'export PDF — le Markdown à rendre est une DONNÉE non fiable.

Le texte d'un rapport vient d'un modèle qui a lu des documents, des mails, des pages web : il peut
contenir du HTML brut (`markdown.markdown()` le laisse passer) qui désigne des ressources
(`<img src="file:///…">`, `<link rel="attachment" href="file:///…">`). WeasyPrint les lirait sur
le serveur et les embarquerait dans le PDF rendu à l'utilisateur. Trois défenses, cumulées :

  1. `assainir_html` : liste blanche de balises/attributs (nh3) — le HTML dangereux disparaît ;
  2. `url_fetcher_data_seulement` : même si quelque chose passait, WeasyPrint ne récupère QUE les
     URL `data:` (il journalise l'exception et rend le PDF sans la ressource) ;
  3. `titre_pour_css` : le titre est aussi injecté dans le CSS (`content: "…"`).

Module volontairement sans dépendance à WeasyPrint : testable partout.
"""
from __future__ import annotations

import base64
import binascii
import re
from urllib.parse import unquote_to_bytes

import nh3


DATA_MAX_OCTETS = 10 * 1024 * 1024   # plafond du texte d'une URL `data:` (10 Mo)


class RessourceRefusee(Exception):
    """Une ressource externe (fichier, réseau) demandée par le document a été refusée."""


def url_fetcher_data_seulement(url: str, *args, **kwargs) -> dict:
    """
    `url_fetcher` WeasyPrint : tout schéma est refusé SAUF `data:` (image intégrée au texte).
    Aucun accès disque, aucun accès réseau. WeasyPrint journalise l'exception et continue sans la
    ressource : le PDF sort, sans elle.
    """
    if not isinstance(url, str) or not url[:5].lower() == "data:":
        raise RessourceRefusee(f"Ressource externe refusée : {str(url)[:80]!r}")
    corps = url[5:]
    entete, sep, donnees = corps.partition(",")
    if not sep:
        raise RessourceRefusee("URL data: mal formée")
    parametres = [p.strip().lower() for p in entete.split(";")]
    mime = parametres[0] or "text/plain"
    if len(donnees) > DATA_MAX_OCTETS:   # une image intégrée démesurée ne doit pas saturer la mémoire
        raise RessourceRefusee("URL data: trop volumineuse")
    try:
        if "base64" in parametres[1:]:
            octets = base64.b64decode(unquote_to_bytes(donnees), validate=False)
        else:
            octets = unquote_to_bytes(donnees)
    except (binascii.Error, ValueError) as e:
        raise RessourceRefusee("URL data: illisible") from e
    if len(octets) > DATA_MAX_OCTETS:   # borne aussi le décodé (bombe de décompression)
        raise RessourceRefusee("URL data: trop volumineuse")
    return {"string": octets, "mime_type": mime}


# Liste blanche adaptée au Markdown rendu (titres, paragraphes, listes, tableaux, code, citations,
# liens, images intégrées). Ni `style`, ni `class` hors code, ni balise active.
_BALISES = {
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "br", "hr", "blockquote", "pre", "code",
    "ul", "ol", "li", "dl", "dt", "dd", "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "strong", "b", "em", "i", "u", "s", "del", "ins", "sub", "sup", "span", "div", "a", "img",
}
_ATTRIBUTS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title"},
    "code": {"class"},
    "th": {"colspan", "rowspan", "align"},
    "td": {"colspan", "rowspan", "align"},
}
_SCHEMAS = {"http", "https", "data"}   # `attribute_filter` précise ensuite le schéma permis PAR attribut
_CLASSE_CODE = re.compile(r"^language-[\w+-]{1,30}$")


def _filtre_attribut(balise: str, attribut: str, valeur: str) -> str | None:
    """Précise la liste blanche : `a href` = http(s) ; `img src` = data: ; classe de code bornée."""
    v = valeur.strip().lower()
    if balise == "a" and attribut == "href":
        return valeur if v.startswith(("http://", "https://")) else None
    if balise == "img" and attribut == "src":
        return valeur if v.startswith("data:") else None
    if balise == "code" and attribut == "class":
        return valeur if _CLASSE_CODE.match(valeur.strip()) else None
    return valeur


def assainir_html(html: str | None) -> str:
    """HTML issu du Markdown → HTML sans balise ni attribut hors liste blanche (nh3)."""
    if not html:
        return ""
    return nh3.clean(
        html,
        tags=_BALISES,
        attributes=_ATTRIBUTS,
        url_schemes=_SCHEMAS,
        link_rel="noopener noreferrer",
        attribute_filter=_filtre_attribut,
        strip_comments=True,
    )


def titre_pour_css(titre: str | None) -> str:
    """Titre sûr dans une chaîne CSS `content: "…"` : ni guillemet, ni antislash, ni saut, ni `<>&`."""
    brut = (titre or "Rapport")
    sur = "".join(c for c in brut if c not in '"\\<>&' and c.isprintable())
    return sur.strip()[:60] or "Rapport"
