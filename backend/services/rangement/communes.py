"""
De quelle commune est une position, ou un nom ? (plan docs/plan-metadonnees-en-masse.md, étape 5, 21/12/2026)
=============================================================================================================
HORS LIGNE (décision D4) : aucune position ne sort de la maison. Les fichiers sont dans `backend/donnees/`, faits par
`scripts/construire-communes.mjs`.

- France : les contours officiels des communes. Le centre ou le village le plus proche se trompe de commune une fois
  sur quatre (mesuré : 73 % de bonnes réponses, contre 98,5 % avec des contours).
- Ailleurs : la ville la plus proche de son bord, à `LOIN_KM` au plus : une grande ville passe devant ses quartiers. Le nom est celui de GeoNames (« London »), le pays en français.
- Une centaine de Mo une fois chargé : `Communes()` se crée pour une passe, puis s'oublie. Le monde ne se charge qu'à la
  première position hors de France.
"""

from __future__ import annotations

import gzip
import json
import math
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

DONNEES = Path(__file__).resolve().parents[2] / "donnees"
Q = 10_000                   # les contours sont en 1/10 000 de degré
CASE = 1_000                 # une case de la grille : un dixième de degré
KM = 111.32                  # un degré de latitude
#: Hors de tout contour : la précision des contours, puis une plage ou un bateau.
BORD_KM, MER_KM = 0.1, 5.0
LOIN_KM = 25.0
#: Rayon d'une ville, à 4 000 habitants au km² ; au plus celui de Londres.
HABITANTS_KM2, RAYON_MAX_KM = 4_000, 20.0
#: Un nom de dossier plus court, ou une commune plus petite, se confond trop souvent avec autre chose.
NOM_MIN, HABITANTS_MIN = 4, 2_000
MOTS_MAX = 8
#: Des communes dont le nom, sur un dossier de photos, dit presque toujours autre chose.
AMBIGUS = frozenset({
    "albert", "angles", "baud", "bonne", "bourg", "cassis", "cours", "croix", "doubs", "fosses", "gorges", "isle", "jardin", "la couture",
    "la creche", "la force", "la garde", "la machine", "la madeleine", "la montagne", "la planche", "la riche",
    "la terrasse", "la tranche", "le blanc", "le diamant", "le moule", "le palais", "le port", "le val", "mana", "orange",
    "ormes", "rives", "roche", "salles", "sales", "saone", "sens", "signes",
})


class Lieu(NamedTuple):
    commune: str
    pays: str


def cle(nom: str) -> str:
    """« Saint-Étienne » et « saint etienne » sont le même nom. PURE."""
    sans = unicodedata.normalize("NFKD", nom.replace("œ", "oe").replace("Œ", "Oe")).encode("ascii", "ignore").decode()
    return " ".join("".join(c if c.isalnum() else " " for c in sans.lower()).split())


def _dedans(x: float, y: float, anneaux: list[list[tuple[int, int]]]) -> bool:
    """Pair-impair sur tous les anneaux d'un polygone : un trou se retire tout seul. PURE."""
    r = False
    for points in anneaux:
        for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                r = not r
    return r


def _distance_km(x: float, y: float, polygones: list) -> float:
    """Jusqu'au bord le plus proche. PURE."""
    kx, ky = KM / Q * math.cos(math.radians(y / Q)), KM / Q
    mieux = math.inf
    for anneaux in polygones:
        for points in anneaux:
            for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
                ax, ay, dx, dy = (x1 - x) * kx, (y1 - y) * ky, (x2 - x1) * kx, (y2 - y1) * ky
                long2 = dx * dx + dy * dy
                t = 0.0 if long2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / long2))
                mieux = min(mieux, math.hypot(ax + t * dx, ay + t * dy))
    return mieux


class Communes:
    def __init__(self) -> None:
        brut = gzip.decompress((DONNEES / "communes_fr.bin.gz").read_bytes())
        n = int.from_bytes(brut[:4], "little")
        self._index: list[list] = json.loads(brut[4:4 + n])          # nom, habitants, x0, y0, x1, y1, début, fin
        self._contours = memoryview(brut)[4 + n:]
        self._grille: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (_, _, x0, y0, x1, y1, _, _) in enumerate(self._index):
            for cx in range(x0 // CASE, x1 // CASE + 1):
                for cy in range(y0 // CASE, y1 // CASE + 1):
                    self._grille[cx, cy].append(i)
        self._noms = {k: c[0] for c in sorted(self._index, key=lambda c: c[1]) if c[1] >= HABITANTS_MIN
                      and len(k := cle(c[0])) >= NOM_MIN and k not in AMBIGUS}
        self._monde: dict[tuple[int, int], list[tuple[float, float, float, str, str]]] | None = None
        self._polygones = lru_cache(maxsize=2_000)(self._decoder)
        self.lieu = lru_cache(maxsize=100_000)(self._lieu)

    # ─── Par le nom ───────────────────────────────────────────────────────────────────────
    def nommee(self, nom: str) -> Lieu | None:
        """La commune française qui porte exactement ce nom (la plus peuplée s'il y en a plusieurs)."""
        trouve = self._noms.get(cle(nom))
        return Lieu(trouve, "France") if trouve else None

    def citees(self, texte: str) -> set[Lieu]:
        """Les communes françaises citées, en mots entiers : « vacances hyeres aout 2007 » → Hyères. Le nom le plus long
        l'emporte : « saint pierre quiberon » n'est pas Quiberon."""
        mots, trouvees, i = cle(texte).split(), set(), 0
        while i < len(mots):
            for fin in range(min(len(mots), i + MOTS_MAX), i, -1):
                if lieu := self.nommee(" ".join(mots[i:fin])):
                    trouvees.add(lieu)
                    i = fin - 1
                    break
            i += 1
        return trouvees

    # ─── Par la position ──────────────────────────────────────────────────────────────────
    def _decoder(self, i: int) -> list:
        d, p = self._contours, self._index[i][6]

        def entier() -> int:
            nonlocal p
            v = decalage = 0
            while True:
                o = d[p]
                p += 1
                v |= (o & 127) << decalage
                if o < 128:
                    return -((v + 1) >> 1) if v & 1 else v >> 1
                decalage += 7

        polygones = []
        for _ in range(entier()):
            anneaux = []
            for _ in range(entier()):
                points, x, y = [], 0, 0
                for _ in range(entier()):
                    x, y = x + entier(), y + entier()
                    points.append((x, y))
                anneaux.append(points)
            polygones.append(anneaux)
        return polygones

    def _lieu(self, latitude: float, longitude: float) -> Lieu | None:
        """La commune et le pays, ou None (pleine mer, désert)."""
        x, y = longitude * Q, latitude * Q
        for i in self._grille.get((int(x // CASE), int(y // CASE)), ()):
            _, _, x0, y0, x1, y1, _, _ = self._index[i]
            if x0 <= x <= x1 and y0 <= y <= y1 and any(_dedans(x, y, a) for a in self._polygones(i)):
                return Lieu(self._index[i][0], "France")
        bord, voisine = self._au_bord(x, y)
        if bord <= BORD_KM:
            return voisine
        loin, ville = self._ville(latitude, longitude)
        if loin <= MER_KM:              # de l'autre côté de la frontière
            return ville
        if bord <= MER_KM:              # une plage, un bateau
            return voisine
        return ville if loin <= LOIN_KM else None

    def _au_bord(self, x: float, y: float) -> tuple[float, Lieu | None]:
        my = MER_KM / KM * Q
        mx = my / max(0.1, math.cos(math.radians(y / Q)))
        candidates = {i for cx in range(int((x - mx) // CASE), int((x + mx) // CASE) + 1)
                      for cy in range(int((y - my) // CASE), int((y + my) // CASE) + 1)
                      for i in self._grille.get((cx, cy), ())}
        mieux, laquelle = math.inf, None
        for i in sorted(candidates):
            nom, _, x0, y0, x1, y1, _, _ = self._index[i]
            if x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my:
                d = _distance_km(x, y, self._polygones(i))
                if d < mieux:
                    mieux, laquelle = d, Lieu(nom, "France")
        return mieux, laquelle

    def _ville(self, latitude: float, longitude: float) -> tuple[float, Lieu | None]:
        """La distance du lieu habité le plus proche, et la ville où l'on est."""
        if self._monde is None:
            self._monde = defaultdict(list)
            for ligne in gzip.decompress((DONNEES / "villes_monde.tsv.gz").read_bytes()).decode().split("\n"):
                nom, pays, la, lo, habitants = ligne.split("\t")
                rayon = min(RAYON_MAX_KM, math.sqrt(int(habitants) / HABITANTS_KM2 / math.pi))
                self._monde[math.floor(float(la)), math.floor(float(lo))].append((float(la), float(lo), rayon, nom, pays))
        kx = KM * math.cos(math.radians(latitude))
        # Une case fait un degré de côté : près des pôles, `LOIN_KM` en couvre plusieurs.
        large = min(180, math.ceil(LOIN_KM / max(kx, 0.1)))
        ici = math.floor(longitude)
        pres = bord = math.inf
        laquelle = None
        for la0 in range(math.floor(latitude) - 1, math.floor(latitude) + 2):
            for lo0 in range(ici - large, ici + large + 1):
                for la, lo, rayon, nom, pays in self._monde.get((la0, (lo0 + 180) % 360 - 180), ()):
                    ecart = abs(lo - longitude)
                    d = math.hypot((la - latitude) * KM, min(ecart, 360 - ecart) * kx)
                    pres = min(pres, d)
                    if d <= LOIN_KM and d - rayon < bord:
                        bord, laquelle = d - rayon, Lieu(nom, pays)
        return pres, laquelle
