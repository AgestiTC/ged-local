"""
Reconnaître un son à son contenu, et le découper en parts de durée bornée — sans décoder ni dépendre de ffmpeg
(absent de l'image).

Les enregistrements Plaud s'appellent « .mp3 » mais sont le plus souvent de l'Ogg Opus (13/12/2026). Un MP3 est une
suite de trames autonomes, un Ogg une suite de pages : on coupe entre deux trames, ou entre deux pages.
"""
from __future__ import annotations

import math
import struct
import zlib


def genre(debut: bytes) -> str | None:
    """« ogg » ou « mp3 » d'après les premiers octets ; None si ce n'est ni l'un ni l'autre."""
    if debut[:4] == b"OggS":
        return "ogg"
    if debut[:3] == b"ID3" or _trame(debut, 0) is not None:
        return "mp3"
    return None


def decouper(b: bytes, secondes: float) -> list[bytes]:
    """
    Les parts du son, dans l'ordre, chacune d'au plus `secondes` environ. Liste VIDE si on ne sait pas couper ce
    contenu : à l'appelant d'envoyer alors le fichier entier.
    """
    g = genre(b)
    return _couper_ogg(b, secondes) if g == "ogg" else _couper_mp3(b, secondes) if g == "mp3" else []


# ─── MP3 ─────────────────────────────────────────────────────────────────────────────────────────────

# kbit/s par index — couche III : MPEG 1, puis MPEG 2 et 2.5.
_DEBITS = {3: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
           2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_FREQUENCES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _trame(b: bytes, i: int) -> tuple[int, float] | None:
    """(taille en octets, durée en secondes) de la trame qui commence en `i`, ou None si ce n'en est pas une."""
    if i + 4 > len(b) or b[i] != 0xFF or b[i + 1] & 0xE0 != 0xE0:
        return None
    version, couche = (b[i + 1] >> 3) & 3, (b[i + 1] >> 1) & 3
    debit, frequence = b[i + 2] >> 4, (b[i + 2] >> 2) & 3
    if version == 1 or couche != 1 or debit in (0, 15) or frequence == 3:
        return None
    hz, mpeg1 = _FREQUENCES[version][frequence], version == 3
    kbits = _DEBITS[3 if mpeg1 else 2][debit]
    taille = (144 if mpeg1 else 72) * kbits * 1000 // hz + ((b[i + 2] >> 1) & 1)
    return taille, (1152 if mpeg1 else 576) / hz


def _debut(b: bytes) -> int:
    """Saute l'étiquette ID3v2 placée en tête."""
    if b[:3] != b"ID3" or len(b) < 10:
        return 0
    return 10 + ((b[6] & 0x7F) << 21 | (b[7] & 0x7F) << 14 | (b[8] & 0x7F) << 7 | b[9] & 0x7F)


def _couper_mp3(b: bytes, secondes: float) -> list[bytes]:
    trames: list[tuple[int, int, float]] = []
    i, total, perdus = _debut(b), 0.0, 0
    while i < len(b):
        t = _trame(b, i)
        # Une vraie trame est suivie d'une autre (ou de la fin) : écarte un faux début trouvé dans les données.
        if t is None or (i + t[0] < len(b) - 4 and not trames and _trame(b, i + t[0]) is None):
            i, perdus = i + 1, perdus + 1
            continue
        taille, duree = t
        # La trame d'en-tête Xing / Info / VBRI annonce la durée TOTALE : elle mentirait sur une part.
        if trames or not any(m in b[i:i + min(taille, 200)] for m in (b"Xing", b"Info", b"VBRI")):
            trames.append((i, min(i + taille, len(b)), duree))
            total += duree
        i += taille
    if not trames or perdus > len(b) // 2:
        return []
    nombre = max(1, math.ceil(total / secondes))
    part, parts, fait = total / nombre, [bytearray() for _ in range(nombre)], 0.0
    for debut, fin, duree in trames:
        parts[min(int(fait / part), nombre - 1)] += b[debut:fin]
        fait += duree
    return [bytes(p) for p in parts if p]


# ─── Ogg Opus ────────────────────────────────────────────────────────────────────────────────────────

_MIROIR = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
_OPUS_HZ = 48000   # l'horloge d'un Ogg Opus, quelle que soit la fréquence d'origine


def _somme(page: bytes) -> int:
    """Somme de contrôle d'une page Ogg : le CRC-32 de zlib, bits en miroir et sans inversion."""
    brut = zlib.crc32(page.translate(_MIROIR), 0xFFFFFFFF) ^ 0xFFFFFFFF
    return int(f"{brut:032b}"[::-1], 2)


def _page(b: bytes, drapeaux: int, horloge: int, rang: int) -> bytes:
    """La même page, avec ses drapeaux, son horloge et son rang refaits."""
    neuve = bytearray(b)
    neuve[5] = drapeaux
    struct.pack_into("<q", neuve, 6, horloge)
    struct.pack_into("<I", neuve, 18, rang)
    struct.pack_into("<I", neuve, 22, 0)
    struct.pack_into("<I", neuve, 22, _somme(bytes(neuve)))
    return bytes(neuve)


def _pages_opus(b: bytes) -> list[bytes]:
    """Les pages du flux Opus, seul : un fichier Plaud en porte un second, inconnu des lecteurs."""
    pages, serie, i = [], None, 0
    while i + 27 <= len(b) and b[i:i + 4] == b"OggS":
        tete = i + 27 + b[i + 26]
        fin = tete + sum(b[i + 27:tete])
        if fin > len(b):
            break   # fichier coupé net : on garde ce qui est entier
        if serie is None and b[tete:tete + 8] == b"OpusHead":
            serie = b[i + 14:i + 18]
        if serie is not None and b[i + 14:i + 18] == serie:
            pages.append(b[i:fin])
        i = fin
    return pages


def _couper_ogg(b: bytes, secondes: float) -> list[bytes]:
    pages = _pages_opus(b)
    # En-têtes : « OpusHead », puis « OpusTags » (une ou plusieurs pages, horloge à zéro).
    n = next((k for k, p in enumerate(pages) if k and struct.unpack_from("<q", p, 6)[0] > 0), 0)
    if n < 2:
        return []
    tetes, corps = pages[:n], pages[n:]
    total = max(struct.unpack_from("<q", p, 6)[0] for p in corps)
    nombre = max(1, math.ceil(total / _OPUS_HZ / secondes))
    parts: list[list[bytes]] = [[]]
    departs, horloge = [0], 0
    for p in corps:
        # Jamais de coupe au milieu d'un paquet à cheval sur deux pages (drapeau « suite »).
        if len(parts) < nombre and horloge >= total * len(parts) / nombre and not p[5] & 1:
            parts.append([])
            departs.append(horloge)
        parts[-1].append(p)
        h = struct.unpack_from("<q", p, 6)[0]
        horloge = h if h >= 0 else horloge
    rendu = []
    for depart, lot in zip(departs, parts):
        sortie = [_page(p, p[5], struct.unpack_from("<q", p, 6)[0], k) for k, p in enumerate(tetes)]
        for k, p in enumerate(lot):
            h = struct.unpack_from("<q", p, 6)[0]
            sortie.append(_page(p, (p[5] & 1) | (4 if k == len(lot) - 1 else 0), h - depart if h >= 0 else h, n + k))
        rendu.append(b"".join(sortie))
    return rendu
