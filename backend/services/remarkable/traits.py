"""
Lire une page `.rm` : des traits (points, épaisseur, couleur) et le texte tapé au clavier.

Deux formats cohabitent sur une même tablette : la version 6 (logiciel 3.x, lue par `rmscene`, ÉPINGLÉ)
et les versions 3 et 5, que gardent les carnets jamais rouverts depuis la mise à jour. Les anciennes
sont un tableau binaire simple, lu ici. Coordonnées rendues : x de 0 à 1404, y vers le bas (la page d'une
reMarkable 2 fait 1404 × 1872 ; une page qu'on a fait défiler peut dépasser).
"""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, field

LARGEUR, HAUTEUR = 1404, 1872
TRAITS_MAX = 60_000
_ENTETE = b"reMarkable .lines file, version="
_GOMMES = (6, 8)
_SURLIGNEURS = (5, 18)
_OMBRE = 23
_COULEURS = {0: (0, 0, 0), 1: (.5, .5, .5), 2: (1, 1, 1), 3: (.98, .8, .2), 4: (.2, .6, .25), 5: (.85, .3, .55),
             6: (.1, .3, .75), 7: (.8, .15, .15), 8: (.5, .5, .5), 9: (1, .92, .25), 10: (.2, .6, .25),
             11: (.2, .65, .75), 12: (.75, .25, .7), 13: (.95, .8, .2)}

# Mise en page du texte tapé, relevée par le projet `rmc` (unités de l'écran).
_HAUT_TEXTE = -88
_INTERLIGNE = {0: 70, 1: 70, 2: 150, 3: 70, 4: 35, 5: 35, 6: 35, 7: 35}
_MARQUES = {2: "# ", 4: "- ", 5: "  - ", 6: "- [ ] ", 7: "- [x] "}


class FormatInconnu(ValueError):
    """Version de fichier que Matothèque ne sait pas lire (logiciel de la tablette trop récent ?)."""


@dataclass
class Trait:
    points: list[tuple[float, float]]
    largeur: float
    couleur: tuple[float, float, float] = (0, 0, 0)
    opacite: float = 1.0


@dataclass
class LigneTapee:
    x: float
    y: float
    texte: str
    style: int = 1


@dataclass
class PageLue:
    traits: list[Trait] = field(default_factory=list)
    lignes: list[LigneTapee] = field(default_factory=list)

    @property
    def texte(self) -> str:
        """Le texte tapé, en Markdown."""
        return "\n".join(_MARQUES.get(li.style, "") + li.texte for li in self.lignes).strip()

    @property
    def vide(self) -> bool:
        return not self.traits and not self.texte


def _style(outil: int, couleur: int, largeur: float) -> tuple[float, tuple, float]:
    if outil in _SURLIGNEURS:
        return max(largeur, 15), _COULEURS.get(couleur if couleur in (3, 4, 5, 9) else 9, _COULEURS[9]), 0.4
    if outil == _OMBRE:
        return largeur, _COULEURS.get(couleur, (0, 0, 0)), 0.3
    return min(max(largeur, 1.2), 40), _COULEURS.get(couleur, (0, 0, 0)), 1.0


def lire(brut: bytes) -> PageLue:
    """Le contenu d'un fichier `.rm`. Vide → page vide. Lève `FormatInconnu` si on ne sait pas le lire."""
    if not brut:
        return PageLue()
    if not brut.startswith(_ENTETE):
        raise FormatInconnu("ce fichier n'est pas une page reMarkable")
    version = brut[len(_ENTETE):len(_ENTETE) + 1]
    try:
        if version == b"6":
            return _lire_v6(brut)
        if version in (b"3", b"5"):
            return _lire_ancien(brut, 5 if version == b"5" else 3)
    except FormatInconnu:
        raise
    except Exception as e:  # noqa: BLE001 — fichier tronqué ou bloc inconnu : une cause lisible
        raise FormatInconnu(f"page illisible ({type(e).__name__})") from e
    raise FormatInconnu(f"format de page version {version.decode('ascii', 'replace')} inconnu : "
                        "le logiciel de la tablette est sans doute plus récent que Matothèque")


def _lire_ancien(brut: bytes, version: int) -> PageLue:
    pos = 43

    def lire_(fmt: str) -> tuple:
        nonlocal pos
        v = struct.unpack_from("<" + fmt, brut, pos)
        pos += struct.calcsize("<" + fmt)
        return v

    page = PageLue()
    (calques,) = lire_("i")
    for _ in range(calques):
        (nb,) = lire_("i")
        if not 0 <= nb <= TRAITS_MAX:
            raise FormatInconnu("nombre de traits invraisemblable")
        for _ in range(nb):
            outil, couleur, _inconnu, base = lire_("iiif")
            if version == 5:
                lire_("f")
            (n,) = lire_("i")
            if not 0 <= n <= 1_000_000:
                raise FormatInconnu("nombre de points invraisemblable")
            pts = [lire_("6f") for _ in range(n)]
            if outil in _GOMMES or not pts:
                continue
            largeur = sum(p[4] for p in pts) / n or base
            page.traits.append(Trait([(p[0], p[1]) for p in pts], *_style(outil, couleur, largeur)))
    return page


def _lire_v6(brut: bytes) -> PageLue:
    from rmscene import read_tree, scene_items as si
    from rmscene.text import TextDocument

    arbre = read_tree(io.BytesIO(brut))
    page, ancres = PageLue(), {}
    if arbre.root_text is not None:
        t = arbre.root_text
        y = t.pos_y + _HAUT_TEXTE
        par_ligne = max(10, int(t.width / 22))   # environ 22 unités par caractère à la taille courante
        for p in TextDocument.from_scene_item(t).contents:
            style = int(p.style.value)
            interligne = _INTERLIGNE.get(style, 70)
            y += interligne
            ancres[p.start_id] = y
            for morceau in p.contents:
                ancres.update(dict.fromkeys(morceau.i, y))
            texte = str(p).replace(" ", "\n")
            page.lignes.append(LigneTapee(t.pos_x + LARGEUR / 2, y, texte, style))
            y += interligne * (max(1, -(-len(texte) // par_ligne)) - 1)

    def parcourir(groupe, dx: float, dy: float) -> None:
        if not groupe.visible.value:
            return   # calque masqué sur la tablette
        if groupe.anchor_id is not None:
            dx += groupe.anchor_origin_x.value if groupe.anchor_origin_x is not None else 0
            dy += ancres.get(groupe.anchor_id.value, 0)
        for enfant in groupe.children.values():
            if isinstance(enfant, si.Group):
                parcourir(enfant, dx, dy)
            elif isinstance(enfant, si.Line) and enfant.points and int(enfant.tool) not in _GOMMES:
                if len(page.traits) >= TRAITS_MAX:
                    raise FormatInconnu("trop de traits sur une page")
                largeur = sum(p.width for p in enfant.points) / len(enfant.points) / 4
                page.traits.append(Trait([(p.x + dx + LARGEUR / 2, p.y + dy) for p in enfant.points],
                                         *_style(int(enfant.tool), int(enfant.color), largeur)))

    parcourir(arbre.root, 0.0, 0.0)
    return page
