"""
Lire la date et la position d'une photo SANS lire la photo (plan docs/plan-metadonnees-en-masse.md, étape 2).

JPEG : l'EXIF est un segment du début du fichier. HEIC : une table du début (`meta`) dit où il se trouve, parfois
bien plus loin. On ne demande donc que les morceaux utiles, par `lire(depuis, longueur)` : 64 Ko le plus souvent.
Le format se juge au contenu, pas à l'extension (des HEIC s'appellent « .jpg »).

Un en-tête abîmé ou absent n'est pas une erreur : la photo n'a simplement ni date ni position. Seules les erreurs
de LECTURE (NAS, disque) remontent à l'appelant.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from services.rangement.infos_documents import lire_exif

Lire = Callable[[int, int], Awaitable[bytes]]

BLOC = 64 * 1024
#: Au-delà, on renonce : un fichier mal formé ne doit pas faire lire toute la photo.
OCTETS_MAX = 1024 * 1024
SEGMENTS_MAX = 64


@dataclass(frozen=True)
class Entete:
    prise: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None


class _Illisible(Exception):
    """En-tête mal formé, coupé ou trop loin : la photo est tenue pour sans EXIF."""


class _Lecteur:
    """Sert `n` octets à partir de `pos`, par blocs, sans relire ce qui est déjà là."""

    def __init__(self, lire: Lire) -> None:
        self._lire = lire
        self._debut, self._bloc = 0, b""
        self.octets = 0

    async def prendre(self, pos: int, n: int) -> bytes:
        ecart = pos - self._debut
        if not 0 <= ecart <= len(self._bloc) - n:
            longueur = max(n, BLOC)
            if self.octets + longueur > OCTETS_MAX:
                raise _Illisible("trop loin")
            self._debut, self._bloc = pos, await self._lire(pos, longueur)
            self.octets += len(self._bloc)
            ecart = 0
        morceau = self._bloc[ecart:ecart + n]
        if len(morceau) < n:
            raise _Illisible("fichier coupé")
        return morceau


# --------------------------------------------------------------------------- #
# Trouver l'EXIF                                                               #
# --------------------------------------------------------------------------- #
async def _exif_jpeg(f: _Lecteur) -> bytes | None:
    pos = 2
    for _ in range(SEGMENTS_MAX):
        debut = await f.prendre(pos, 4)
        if debut[0] != 0xFF:
            return None
        if debut[1] == 0xFF:                        # octet de remplissage
            pos += 1
            continue
        if debut[1] in (0xDA, 0xD9):                # l'image commence : plus d'en-tête
            return None
        longueur = int.from_bytes(debut[2:4], "big")
        if longueur < 2:
            return None
        if debut[1] == 0xE1 and longueur >= 8 and await f.prendre(pos + 4, 6) == b"Exif\0\0":
            return await f.prendre(pos + 4, longueur - 2)
        pos += 2 + longueur
    return None


def _boites(d: bytes):
    """Les boîtes ISO (type, contenu) mises bout à bout dans `d`."""
    pos = 0
    while pos + 8 <= len(d):
        taille, nom = struct.unpack_from(">I4s", d, pos)
        entete = 8
        if taille == 1:
            taille, entete = struct.unpack_from(">Q", d, pos + 8)[0], 16
        elif taille == 0:
            taille = len(d) - pos
        if taille < entete or pos + taille > len(d):
            raise _Illisible("boîte mal formée")
        yield nom, d[pos + entete:pos + taille]
        pos += taille


def _numero_exif(iinf: bytes) -> int | None:
    for nom, b in _boites(iinf[6 if iinf[0] == 0 else 8:]):
        if nom != b"infe" or b[0] < 2:
            continue
        fin = 6 if b[0] == 2 else 8                 # numéro sur 2 ou 4 octets
        if b[fin + 2:fin + 6] == b"Exif":
            return int.from_bytes(b[4:fin], "big")
    return None


def _place(iloc: bytes, numero: int) -> tuple[int, int] | None:
    """(début, longueur) de l'élément dans le fichier."""
    version, pos = iloc[0], 4

    def nombre(n: int) -> int:
        nonlocal pos
        if pos + n > len(iloc):
            raise _Illisible("table coupée")
        pos += n
        return int.from_bytes(iloc[pos - n:pos], "big")

    a, b = nombre(1), nombre(1)
    t_debut, t_longueur, t_base, t_index = a >> 4, a & 15, b >> 4, (b & 15) if version in (1, 2) else 0
    for _ in range(nombre(2 if version < 2 else 4)):
        courant = nombre(2 if version < 2 else 4)
        methode = nombre(2) & 15 if version in (1, 2) else 0
        nombre(2)                                   # référence du fichier : lui-même
        base, morceaux = nombre(t_base), []
        for _ in range(nombre(2)):
            nombre(t_index)
            debut = nombre(t_debut)
            morceaux.append((base + debut, nombre(t_longueur)))
        if courant == numero:
            return morceaux[0] if methode == 0 and len(morceaux) == 1 else None
    return None


async def _exif_heic(f: _Lecteur) -> bytes | None:
    pos = 0
    for _ in range(SEGMENTS_MAX):
        taille, nom = struct.unpack(">I4s", await f.prendre(pos, 8))
        if nom != b"meta":
            if taille < 8:                          # jusqu'à la fin du fichier, ou taille sur 64 bits (l'image)
                return None
            pos += taille
            continue
        tables = dict(_boites((await f.prendre(pos, taille))[12:]))
        if b"iinf" not in tables or b"iloc" not in tables:
            return None
        numero = _numero_exif(tables[b"iinf"])
        place = _place(tables[b"iloc"], numero) if numero is not None else None
        if place is None or place[1] < 8:
            return None
        bloc = await f.prendre(*place)
        return bloc[4 + int.from_bytes(bloc[:4], "big"):]    # 4 octets : où commence l'EXIF dans l'élément
    return None


# --------------------------------------------------------------------------- #
# Comprendre l'EXIF                                                            #
# --------------------------------------------------------------------------- #
def position(latitude: object, longitude: object) -> tuple[float, float] | None:
    """Une position crédible, ou None : (0, 0) est un GPS qui n'a pas trouvé ses satellites."""
    try:
        lat, lon = float(latitude), float(longitude)  # type: ignore[arg-type]
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)) or abs(lat) > 90 or abs(lon) > 180 or (lat, lon) == (0, 0):
        return None
    return round(lat, 6), round(lon, 6)


def _degres(valeurs: object, sens: object) -> float | None:
    try:
        d, m, s = (float(v) for v in valeurs)  # type: ignore[union-attr]
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    total = d + m / 60 + s / 3600
    return -total if str(sens).strip("\0 ").upper()[:1] in ("S", "W") else total


def comprendre(exif: bytes) -> Entete:
    from PIL import Image
    try:
        e = Image.Exif()
        e.load(exif)
        details, gps = e.get_ifd(0x8769), e.get_ifd(0x8825)
        # Prise de vue, sinon numérisation. Pas « Date/Time » (0x0132) : un logiciel de retouche la change.
        prise = lire_exif(details.get(0x9003)) or lire_exif(details.get(0x9004))
        ou = position(_degres(gps.get(2), gps.get(1)), _degres(gps.get(4), gps.get(3)))
    except Exception:  # noqa: BLE001 — fichier venu d'ailleurs, éventuellement abîmé : Pillow lève de tout
        return Entete()
    return Entete(prise, *(ou or (None, None)))


async def lire_entete(lire: Lire) -> tuple[Entete, int]:
    """(ce que dit la photo, octets lus). Lève seulement ce que `lire` lève."""
    f = _Lecteur(lire)
    try:
        debut = await f.prendre(0, 12)
        if debut[:2] == b"\xff\xd8":
            exif = await _exif_jpeg(f)
        elif debut[4:8] == b"ftyp":
            exif = await _exif_heic(f)
        else:
            exif = None
    except (_Illisible, struct.error, IndexError):
        exif = None
    return (comprendre(exif) if exif else Entete()), f.octets


# --------------------------------------------------------------------------- #
# Ce que Tika a déjà lu                                                        #
# --------------------------------------------------------------------------- #
#: Tika 3 et Tika 4 (préfixe « img: ») n'écrivent pas les mêmes clés. La date « modifiée » n'est pas prise.
_CLES_DATE = ("exif:DateTimeOriginal", "img:Exif SubIFD:Date/Time Original", "Exif SubIFD:Date/Time Original",
              "img:Exif SubIFD:Date/Time Digitized", "Exif SubIFD:Date/Time Digitized")


def entete_de_tika(meta: dict) -> Entete:
    def un(cle: str) -> object:
        v = meta.get(cle)
        return v[0] if isinstance(v, list) and v else v

    prise = next((d for c in _CLES_DATE if (d := lire_exif(un(c)))), None)
    return Entete(prise, *(position(un("geo:lat"), un("geo:long")) or (None, None)))
