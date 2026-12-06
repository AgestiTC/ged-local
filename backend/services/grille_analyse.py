"""
Grille d'analyse des offres — remplir le classeur Excel FOURNI, critère par critère.
=====================================================================================
Le tableau comparatif classique met un candidat par ligne et un critère par colonne. Une grille
d'analyse d'offres (RAO de marché public) fait l'inverse : les CRITÈRES sont en lignes (libellé,
documents à analyser, points), et chaque candidat occupe un BLOC de colonnes « Avis · Note sur
10 · Note finale » sous son nom (`{{NOM_SOCIETE}}`). La note finale y est souvent une formule.

Ce module :
  - reconnaît cette disposition (`detecter_grille`) — sans elle, le comparatif garde son
    comportement habituel ;
  - fait évaluer UN critère pour UN candidat par l'IA (`evaluer_critere`) : avis motivé + note ;
  - réécrit le classeur d'origine (`remplir_grille`) : nom, avis et note dans les cellules
    prévues, mise en forme et formules intactes.

Demande du 01/10/2026 : grille `MA26001_RAO_Lot1.xlsx`, offres CES et OTV.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from io import BytesIO
from pathlib import Path

from logger import get_logger

log = get_logger(__name__)

# Cellule écrite quand l'IA n'a rien rendu d'exploitable (même convention que le comparatif :
# un échec ne doit jamais passer pour un avis).
AVIS_ECHEC_IA = "⚠ Échec de l'IA"

LIGNES_ENTETE_MAX = 30          # l'en-tête « Avis / Note » est cherché dans les premières lignes

# Intitulés reconnus (normalisés par `_norm` : minuscules, sans accents). Le 01/10/2026, seule la
# grille MA26001 était connue (« Avis », « Note sur 10 », « Libellé ») ; le 11/10, la grille
# MA26041 n'a pas été reconnue et le comparatif l'a refusée (« aucune colonne en ligne 1 ») :
# d'une grille à l'autre, les mêmes colonnes portent d'autres mots.
_AVIS = ("avis", "commentaire", "appreciation", "observation", "justification", "motivation")
_NOTE = ("note", "notation", "score", "point")
_NOTE_EXCLUS = ("final", "total", "ponder", "maxi")
_LIBELLE = ("libelle", "critere", "sous critere", "sous-critere", "intitule", "designation")
_POIDS = ("point", "ponderation", "coef", "poids", "bareme")

# Nom de candidat GÉNÉRIQUE laissé par le modèle (« candidat #01 », « Entreprise 2 »…) : à remplacer
# par le vrai nom — avant, seuls les `{{…}}` et les cases vides l'étaient (grille MA26041, 11/10/2026).
_NOM_GENERIQUE = re.compile(r"^(candidat|societe|entreprise|soumissionnaire|offre|lot)s?\s*(n|no|#)?\s*\d*$")
_ECHELLE = re.compile(r"(?:sur|/)\s*(\d+(?:[.,]\d+)?)")
NOTE_MAX_DEFAUT = 10.0

# Barème écrit dans le classeur (30/10/2026 — ROADMAP « barème lu dans la grille ») : un niveau par
# cellule ou par ligne de cellule, « 0 = Absent », « 4 : Insuffisant », « 10 → Complet »… ; ou un
# petit tableau note | libellé sous un titre « Barème » / « Échelle de notation ». Sans lui, l'IA
# notait sur sa propre idée de « 7 sur 10 ».
_BAREME_NIVEAU = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*(?:pts?|points?)?\s*(?:=|:|→|->|–|—)\s*(\S.{0,150}?)\s*$", re.I)
_BAREME_TITRE = ("bareme", "echelle", "grille de notation", "notation", "cotation")
BAREME_NIVEAUX_MAX = 12          # au-delà, ce n'est plus un barème mais un tableau de données
# Caractères de documents par évaluation. num_ctx = 16 384 tokens, ~3 caractères par token en
# français : 24 000 caractères ≈ 8 000 tokens, le reste pour les consignes et l'AVIS. À 40 000
# (01/10/2026), le prompt remplissait presque tout le contexte : plus de place pour répondre,
# fenêtre glissante, génération sans fin, 504 de la passerelle après 300 s — à chaque critère.
BUDGET_CRITERE = 24_000
# Part des « documents du marché » (CCTP, règlement) par critère : prise SUR le budget du critère,
# le prompt reste donc de la même taille (11/10/2026 — confronter l'offre aux exigences).
BUDGET_EXIGENCES = 6_000
MAX_CHARS_PAR_DOC = 12_000
TOKENS_AVIS_MAX = 1_000         # un avis de 3 à 6 phrases + la note : large
ESSAIS_EVALUATION = 2           # un second tirage avant de conclure « Échec de l'IA »

_PLACEHOLDER = re.compile(r"\{\{.*?\}\}")


def _norm(texte: object) -> str:
    """Minuscules, sans accents ni espaces superflus — pour comparer des en-têtes."""
    s = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


@dataclass
class Bloc:
    """Colonnes d'un candidat. `nom_cellule` = cellule du nom (souvent fusionnée au-dessus)."""
    nom_cellule: str
    col_avis: int
    col_note: int | None
    nom: str = ""           # nom déjà écrit dans la grille (sert à placer chaque candidat dans SA colonne)


@dataclass
class Critere:
    ligne: int
    libelle: str            # texte complet de la cellule (titre + sous-critères)
    documents: str          # « Documents analysés » — pièces à lire en priorité
    points: float | None    # « Points par sous critère »
    # Grille en sections (candidats en colonnes, 04/11/2026) : la note a SA ligne, sous le critère,
    # et sa propre échelle (« Note sous-critère n°1 sur 25 »). None = même ligne / échelle de la grille.
    ligne_note: int | None = None
    note_max: float | None = None

    @property
    def titre(self) -> str:
        """Première ligne du libellé : sert de nom de critère (colonnes, Markdown, PDF)."""
        return (self.libelle.strip().splitlines() or [""])[0].strip()


@dataclass
class Grille:
    feuille: str
    ligne_entete: int
    blocs: list[Bloc] = field(default_factory=list)
    criteres: list[Critere] = field(default_factory=list)
    # Échelle lue dans l'en-tête (« Note sur 20 ») ; 10 à défaut. Avant le 11/10/2026, la note était
    # toujours bornée à 10 — sur une grille « sur 20 », l'IA ne pouvait pas dépasser la moitié.
    note_max: float = NOTE_MAX_DEFAUT
    # Niveaux du barème lus dans le classeur, triés : [{note, libelle}] ; [] si la grille n'en dit rien.
    bareme: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Grille":
        return cls(   # les clés en plus (`fichier` : copie du classeur) sont ignorées
            feuille=d["feuille"], ligne_entete=d["ligne_entete"],
            blocs=[Bloc(**b) for b in d.get("blocs", [])],
            criteres=[Critere(**c) for c in d.get("criteres", [])],
            note_max=float(d.get("note_max") or NOTE_MAX_DEFAUT),   # analyses lancées avant : sur 10
            bareme=list(d.get("bareme") or []),                    # avant le 30/10/2026 : pas de barème
        )


def _cellule_haut_gauche(ws, ligne: int, col: int) -> str:
    """Coordonnée de la cellule qui porte la valeur (la 1ʳᵉ d'une plage fusionnée)."""
    for plage in ws.merged_cells.ranges:
        if plage.min_row <= ligne <= plage.max_row and plage.min_col <= col <= plage.max_col:
            return ws.cell(row=plage.min_row, column=plage.min_col).coordinate
    return ws.cell(row=ligne, column=col).coordinate


def _est_note(entete: str) -> bool:
    """« Note sur 10 », « Notation », « Points obtenus »… mais ni la note finale ni le total."""
    return entete.startswith(_NOTE) and not any(x in entete for x in _NOTE_EXCLUS)


def _colonne_la_plus_textuelle(ws, ligne_entete: int, colonnes: list[int]) -> int | None:
    """Parmi `colonnes`, celle qui a le plus de cellules texte non vides sous l'en-tête (au moins 2)."""
    meilleure, max_textes = None, 1
    for c in colonnes:
        textes = 0
        for r in range(ligne_entete + 1, ws.max_row + 1):
            v = ws.cell(row=r, column=c).value
            textes += isinstance(v, str) and bool(v.strip())
        if textes > max_textes:
            meilleure, max_textes = c, textes
    return meilleure


def _echelle(entete: str) -> float | None:
    """« note sur 20 », « notation /20 » → 20.0 ; None si l'en-tête ne dit rien."""
    m = _ECHELLE.search(entete)
    return float(m.group(1).replace(",", ".")) if m else None


def _ancre_nom(ws, ligne: int, col: int, col_min: int) -> str:
    """
    Cellule qui porte le nom du candidat au-dessus de la colonne `col` : la plage fusionnée qui la
    couvre, sinon la dernière cellule non vide à sa gauche (jusqu'à `col_min`) — c'est ainsi que
    s'affiche un texte « centré sur plusieurs colonnes » (grille MA26041 : « candidat #01 » en C1
    couvre C à F, sans fusion). "" si rien.
    """
    fusion = _cellule_haut_gauche(ws, ligne, col)
    if ws[fusion].value not in (None, ""):
        return fusion
    for c in range(col, col_min - 1, -1):
        if ws.cell(row=ligne, column=c).value not in (None, ""):
            return ws.cell(row=ligne, column=c).coordinate
    return fusion


def _nombre_cellule(v: object) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*\d+(?:[.,]\d+)?\s*", v):
        return float(v.replace(",", "."))
    return None


def lire_bareme(wb, exclure: set[tuple[str, str]] = frozenset()) -> list[dict]:
    """
    Niveaux du barème écrits n'importe où dans le classeur, triés par note : [{note, libelle}].
    Deux formes : « N = libellé » (une cellule, ou une ligne d'une cellule) ; tableau note | libellé
    sous un titre « Barème » / « Échelle »… `exclure` = cellules (feuille, coordonnée) déjà envoyées
    à l'IA autrement — les libellés de critères, qui peuvent contenir leur propre « 0 = … ».
    Rend [] s'il y a moins de 2 niveaux (un « 3 : … » isolé n'est pas un barème).
    """
    niveaux: dict[float, str] = {}
    for ws in wb.worksheets:
        for ligne in ws.iter_rows():
            for cell in ligne:
                v = cell.value
                if not isinstance(v, str) or (ws.title, cell.coordinate) in exclure:
                    continue
                for morceau in v.splitlines():
                    m = _BAREME_NIVEAU.match(morceau)
                    if m:
                        niveaux.setdefault(float(m.group(1).replace(",", ".")), m.group(2).strip())
                # Tableau sous un titre : nombre dans la colonne du titre, libellé à sa droite.
                titre = _norm(v)
                if len(titre) > 40 or not titre.startswith(_BAREME_TITRE):
                    continue
                trouves: dict[float, str] = {}
                for r in range(cell.row + 1, min(cell.row + BAREME_NIVEAUX_MAX + 1, ws.max_row) + 1):
                    note = _nombre_cellule(ws.cell(row=r, column=cell.column).value)
                    libelle = ws.cell(row=r, column=cell.column + 1).value
                    if note is None or not isinstance(libelle, str) or not libelle.strip() \
                            or len(libelle) > 150 or _nombre_cellule(libelle) is not None:
                        break
                    trouves.setdefault(note, libelle.strip())
                if len(trouves) >= 2:
                    for note, libelle in trouves.items():
                        niveaux.setdefault(note, libelle)
    if len(niveaux) < 2 or len(niveaux) > BAREME_NIVEAUX_MAX:
        return []
    return [{"note": n, "libelle": niveaux[n]} for n in sorted(niveaux)]


def _ouvrir(chemin: Path, data_only: bool = False):
    import openpyxl
    return openpyxl.load_workbook(str(chemin), data_only=data_only)


def detecter_grille(chemin: Path) -> Grille | None:
    """
    Reconnaît une grille d'analyse : une ligne d'en-tête avec au moins une cellule « Avis »
    suivie d'une « Note … » (hors « note finale »), et une colonne de libellés de critères.
    Rend None pour tout autre classeur — le comparatif classique s'applique alors.
    """
    try:
        wb = _ouvrir(chemin)
    except Exception as e:  # noqa: BLE001 — classeur illisible : pas une grille
        log.warning("Grille : classeur illisible", erreur=str(e))
        return None

    for ws in wb.worksheets:
        for ligne in range(1, min(ws.max_row, LIGNES_ENTETE_MAX) + 1):
            entetes = {c: _norm(ws.cell(row=ligne, column=c).value) for c in range(1, ws.max_column + 1)}
            cols_avis = [c for c, v in entetes.items() if v.startswith(_AVIS)]
            if not cols_avis:
                continue

            blocs: list[Bloc] = []
            for i, col_avis in enumerate(cols_avis):
                fin = cols_avis[i + 1] if i + 1 < len(cols_avis) else ws.max_column + 1
                col_note = next((c for c in range(col_avis + 1, fin) if _est_note(entetes[c])), None)
                nom = _ancre_nom(ws, ligne - 1, col_avis, cols_avis[0]) if ligne > 1 else ""
                # Plusieurs paires « Avis / Note » sous le MÊME nom de candidat : seule la 1re est à
                # l'IA, les suivantes restent à la commission (MA26041 : 10 paires, 5 candidats).
                if nom and any(b.nom_cellule == nom for b in blocs):
                    continue
                blocs.append(Bloc(nom_cellule=nom, col_avis=col_avis, col_note=col_note))
            if not any(b.col_note for b in blocs):
                continue
            col_note_1 = next(b.col_note for b in blocs if b.col_note)
            echelle_entete = _echelle(entetes[col_note_1])
            note_max = echelle_entete or NOTE_MAX_DEFAUT

            avant = [c for c in entetes if c < cols_avis[0]]
            col_libelle = next((c for c in avant if entetes[c].startswith(_LIBELLE)), None)
            col_docs = next((c for c in avant if "document" in entetes[c]), None)
            col_points = next((c for c in avant if entetes[c].startswith(_POIDS)), None)
            if col_libelle is None:
                # Aucun intitulé reconnu : les libellés sont dans la colonne qui, avant les blocs,
                # porte le plus de texte sous l'en-tête.
                col_libelle = _colonne_la_plus_textuelle(
                    ws, ligne, [c for c in avant if c not in (col_docs, col_points)])
            if col_libelle is None:
                continue

            criteres: list[Critere] = []
            for r in range(ligne + 1, ws.max_row + 1):
                libelle = ws.cell(row=r, column=col_libelle).value
                if not isinstance(libelle, str) or not libelle.strip():
                    continue
                points = ws.cell(row=r, column=col_points).value if col_points else None
                criteres.append(Critere(
                    ligne=r,
                    libelle=libelle.strip(),
                    documents=str(ws.cell(row=r, column=col_docs).value or "").strip() if col_docs else "",
                    points=float(points) if isinstance(points, (int, float)) else None,
                ))
            if criteres:
                exclure = {(ws.title, ws.cell(row=c.ligne, column=col_libelle).coordinate) for c in criteres}
                bareme = lire_bareme(wb, exclure)
                if bareme and echelle_entete is None:
                    # « Note » sans « sur N » : le barème donne l'échelle (s'il va au-delà de 10).
                    note_max = max(note_max, bareme[-1]["note"])
                # Un niveau au-delà de l'échelle de la grille la contredit : il n'est pas repris.
                bareme = [b for b in bareme if 0 <= b["note"] <= note_max]
                return Grille(feuille=ws.title, ligne_entete=ligne, blocs=blocs, criteres=criteres,
                              note_max=note_max, bareme=bareme if len(bareme) >= 2 else [])
    return _detecter_en_sections(wb)


_ENTETE_CANDIDATS = ("candidat", "soumissionnaire", "entreprise", "societe")


def _detecter_en_sections(wb) -> Grille | None:
    """
    Grille EN SECTIONS, candidats en colonnes (RAO MA26049/MA26050, 04/11/2026) :

        Notation technique
        Candidats            | NOM 1 | NOM 2 | …      ← ligne d'en-tête (noms des candidats)
        Sous-critère n°1 : … |       |       |        ← critère : l'AVIS va dans la case du candidat
        Note … sur 25        |       |       |        ← la NOTE, avec son échelle
        Note provisoire …    | =…    | =…    |        ← formules : jamais touchées

    Un critère = une ligne dont les cases des candidats sont VIDES, suivie d'une ligne « Note … »
    elle aussi vide. Un bloc déjà rempli (prix, montants) ou calculé n'est donc jamais pris.
    """
    for ws in wb.worksheets:
        entete = None
        for ligne in range(1, min(ws.max_row, LIGNES_ENTETE_MAX) + 1):
            if _norm(ws.cell(row=ligne, column=1).value).startswith(_ENTETE_CANDIDATS):
                cols = [c for c in range(2, ws.max_column + 1) if ws.cell(row=ligne, column=c).value not in (None, "")]
                if len(cols) >= 2:
                    entete = (ligne, cols)
                    break
        if not entete:
            continue
        ligne_entete, cols = entete

        def vide(r: int) -> bool:
            return all(ws.cell(row=r, column=c).value in (None, "") for c in cols)

        criteres: list[Critere] = []
        for r in range(ligne_entete + 1, ws.max_row):
            libelle = ws.cell(row=r, column=1).value
            suivant = _norm(ws.cell(row=r + 1, column=1).value)
            if not isinstance(libelle, str) or not libelle.strip() or _norm(libelle).startswith(("note",) + _ENTETE_CANDIDATS):
                continue
            if not suivant.startswith("note") or not vide(r) or not vide(r + 1):
                continue
            echelle = _echelle(suivant)
            criteres.append(Critere(ligne=r, libelle=libelle.strip(), documents="", points=echelle,
                                    ligne_note=r + 1, note_max=echelle))
        if not criteres:
            continue
        blocs = [Bloc(nom_cellule=ws.cell(row=ligne_entete, column=c).coordinate, col_avis=c, col_note=c,
                      nom=str(ws.cell(row=ligne_entete, column=c).value).strip()) for c in cols]
        note_max = max((c.note_max for c in criteres if c.note_max), default=NOTE_MAX_DEFAUT)
        return Grille(feuille=ws.title, ligne_entete=ligne_entete, blocs=blocs, criteres=criteres,
                      note_max=note_max, bareme=[])
    return None


def echelle_critere(critere: Critere, grille: Grille) -> float:
    """Échelle de la note de CE critère (« sur 25 »), sinon celle de la grille."""
    return critere.note_max or grille.note_max


def _cle_nom(texte: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", _norm(texte))


def blocs_pour_groupes(grille: Grille, groupes: list[dict]) -> list[Bloc | None]:
    """
    Bloc de CHAQUE groupe, aligné sur `groupes`. Une grille qui porte déjà les noms des candidats
    est remplie PAR NOM (même nom, ou l'un contenu dans l'autre) : l'ordre des sous-dossiers n'a
    aucune raison d'être celui des colonnes. Les blocs sans nom réel (vides, « candidat #01 »)
    servent ensuite, dans l'ordre, aux groupes restants ; un groupe sans colonne reçoit None
    (il reste dans le tableau, la grille n'est pas écrite pour lui).
    """
    def nomme(b: Bloc) -> bool:
        return bool(b.nom) and not _PLACEHOLDER.search(b.nom) and not _NOM_GENERIQUE.match(_norm(b.nom))

    resultat: list[Bloc | None] = [None] * len(groupes)
    libres = list(grille.blocs)
    nommes = [b for b in libres if nomme(b)]
    if nommes:
        for strict in (True, False):
            for i, g in enumerate(groupes):
                if resultat[i] is not None:
                    continue
                cle = _cle_nom(g.get("nom"))
                candidats = [b for b in nommes if b in libres and (
                    _cle_nom(b.nom) == cle if strict else
                    len(cle) >= 3 and len(_cle_nom(b.nom)) >= 3 and (cle in _cle_nom(b.nom) or _cle_nom(b.nom) in cle))]
                if len(candidats) == 1:
                    resultat[i] = candidats[0]
                    libres.remove(candidats[0])
    anonymes = [b for b in libres if not nomme(b)]
    for i in range(len(groupes)):
        if resultat[i] is None and anonymes:
            resultat[i] = anonymes.pop(0)
    return resultat


def appliquer_correction(grille: Grille, correction: dict) -> Grille:
    """
    Grille détectée, corrigée par l'utilisateur AVANT le lancement (ROADMAP step 2, 31/10/2026) :
    `criteres` = [{ligne, nom, points, actif}] — renommer (1ʳᵉ ligne du libellé, le détail reste
    envoyé à l'IA), repondérer, écarter (`actif: false` : la ligne reste à la commission) ;
    `bareme` = [{note, libelle}] remplace celui lu ([] le retire) ; `note_max` change l'échelle.
    Une ligne inconnue est ignorée (on ne crée pas de critère hors de la grille : il n'aurait pas
    de case où écrire). Rend une NOUVELLE grille ; ValueError s'il ne reste aucun critère.
    """
    corrigee = Grille.from_dict(grille.to_dict())
    if correction.get("note_max"):
        corrigee.note_max = float(correction["note_max"])

    par_ligne = {int(c["ligne"]): c for c in correction.get("criteres") or [] if c.get("ligne") is not None}
    criteres: list[Critere] = []
    for cr in corrigee.criteres:
        c = par_ligne.get(cr.ligne)
        if c is None:
            criteres.append(cr)
            continue
        if c.get("actif") is False:
            continue
        nom = str(c.get("nom") or "").strip()
        if nom and nom != cr.titre:
            reste = cr.libelle.strip().splitlines()[1:]
            cr.libelle = "\n".join([nom, *reste])
        if "points" in c:
            cr.points = float(c["points"]) if isinstance(c["points"], (int, float)) else None
        criteres.append(cr)
    if not criteres:
        raise ValueError("Aucun critère retenu dans la grille : gardez-en au moins un.")
    corrigee.criteres = criteres

    if correction.get("bareme") is not None:
        niveaux: dict[float, str] = {}
        for b in correction["bareme"]:
            libelle = str(b.get("libelle") or "").strip()
            try:
                note = float(b.get("note"))
            except (TypeError, ValueError):
                continue
            if libelle and 0 <= note <= corrigee.note_max:
                niveaux.setdefault(note, libelle)
        corrigee.bareme = ([{"note": n, "libelle": niveaux[n]} for n in sorted(niveaux)]
                           if len(niveaux) >= 2 else [])
    else:
        corrigee.bareme = [b for b in corrigee.bareme if b["note"] <= corrigee.note_max]
    return corrigee


def texte_bareme(bareme: list[dict]) -> str:
    """« - 0 = Absent\n- 10 = Complet » — tel qu'il est envoyé à l'IA et affiché."""
    return "\n".join(f"- {b['note']:g} = {b['libelle']}" for b in bareme)


@dataclass
class CritereListe:
    titre: str
    points: float | None

    @property
    def colonne(self) -> str:
        """Nom de colonne du comparatif : la pondération y figure, l'IA comme la commission la voient."""
        return f"{self.titre} ({self.points:g} pts)" if self.points is not None else self.titre


def lire_liste_criteres(chemin: Path) -> list[CritereListe]:
    """
    Grille SANS bloc « Avis / Note » par candidat : une simple liste de critères EN LIGNES, sous un
    en-tête « Critère » / « Libellé » / « Intitulé »… placé n'importe où dans les premières lignes,
    avec une éventuelle colonne de pondération. Rend [] si rien de tel (au moins 2 critères) ;
    sinon le comparatif classique s'applique, ces critères pour colonnes.
    """
    try:
        wb = _ouvrir(chemin, data_only=True)   # pondérations éventuellement calculées par formule
    except Exception as e:  # noqa: BLE001 — classeur illisible
        log.warning("Grille : classeur illisible", erreur=str(e))
        return []

    for ws in wb.worksheets:
        for ligne in range(1, min(ws.max_row, LIGNES_ENTETE_MAX) + 1):
            entetes = {c: _norm(ws.cell(row=ligne, column=c).value) for c in range(1, ws.max_column + 1)}
            col_libelle = next((c for c, v in entetes.items() if v.startswith(_LIBELLE)), None)
            # Un TITRE (« Critères d'attribution », seul sur sa ligne) n'est pas un en-tête.
            if col_libelle is None or sum(1 for v in entetes.values() if v) < 2:
                continue
            col_points = next((c for c, v in entetes.items()
                               if c != col_libelle and v.startswith(_POIDS)), None)
            criteres: list[CritereListe] = []
            for r in range(ligne + 1, ws.max_row + 1):
                valeur = ws.cell(row=r, column=col_libelle).value
                if not isinstance(valeur, str) or not valeur.strip():
                    continue
                titre = valeur.strip().splitlines()[0].strip()
                if _norm(titre).startswith(("total", "sous-total", "sous total", "note finale")):
                    continue
                points = ws.cell(row=r, column=col_points).value if col_points else None
                criteres.append(CritereListe(
                    titre=titre, points=float(points) if isinstance(points, (int, float)) else None))
            if len(criteres) >= 2:
                return criteres
    return []


def cellules_ligne_1(chemin: Path) -> list[str]:
    """Textes non vides de la ligne 1 de la feuille active ([] si illisible)."""
    try:
        wb = _ouvrir(chemin, data_only=True)
        return [str(v).strip() for v in next(wb.active.iter_rows(min_row=1, max_row=1, values_only=True), ())
                if isinstance(v, str) and v.strip()]
    except Exception as e:  # noqa: BLE001 — classeur illisible
        log.warning("Grille : classeur illisible", erreur=str(e))
        return []


def entetes_ligne_1(chemin: Path) -> list[str]:
    """
    En-têtes de colonnes de la ligne 1 — ou [] si elle ne porte qu'UNE cellule : c'est un titre
    (« MA26049 - Analyse des offres »), pas des critères. Le 04/11/2026, ce titre est devenu l'unique
    critère d'une analyse : l'IA, invitée à remplir ce seul champ, rédigeait une analyse entière
    sous ses propres rubriques, et chaque candidat finissait en « aucune valeur exploitable ».
    """
    cellules = cellules_ligne_1(chemin)
    return cellules if len(cellules) >= 2 else []


def apercu_classeur(chemin: Path, apprises: list[dict] | None = None) -> dict:
    """
    Ce que le Tableau comparatif fera de ce classeur — affiché AVANT le lancement, pour qu'une
    grille mal reconnue se voie tout de suite (et pas par un refus au lancement, cf. 11/10/2026).
    `type` : grille (remplie telle quelle) · liste (critères en lignes, tableau à part) ·
    colonnes (en-têtes de la ligne 1) · inconnu.
    """
    grille = detecter_grille(chemin)
    apprise = False
    if grille is None and apprises:
        # Forme inconnue des règles mais déjà apprise par l'IA locale (services/grille_apprise).
        from services.grille_apprise import reconnaitre
        grille = reconnaitre(chemin, apprises)
        apprise = grille is not None
    if grille:
        bareme = (f" Barème lu : {len(grille.bareme)} niveaux, de {grille.bareme[0]['note']:g} "
                  f"({grille.bareme[0]['libelle']}) à {grille.bareme[-1]['note']:g} "
                  f"({grille.bareme[-1]['libelle']}) — l'IA notera selon ce barème."
                  if grille.bareme else " Aucun barème lu dans le classeur : précisez-le dans les consignes si besoin.")
        return {
            "type": "grille",
            "criteres": [{"nom": c.titre, "points": c.points, "documents": c.documents or None,
                          "ligne": c.ligne} for c in grille.criteres],
            "nb_candidats": len(grille.blocs),
            "bareme": grille.bareme,
            "note_max": grille.note_max,
            "message": f"Grille d'analyse reconnue : {len(grille.criteres)} critère(s), "
                       f"{len(grille.blocs)} candidat(s) au plus, notes sur "
                       + (" / ".join(f"{e:g}" for e in sorted({c.note_max for c in grille.criteres if c.note_max}))
                          + " selon le critère"
                          if len({c.note_max for c in grille.criteres if c.note_max}) > 1 else f"{grille.note_max:g}")
                       + ". "
                       "Elle sera rendue remplie, formules intactes."
                       + (" (Structure apprise par l'IA locale de Matothèque.)" if apprise else "") + bareme,
            "apprise": apprise,
        }
    liste = lire_liste_criteres(chemin)
    if liste:
        return {
            "type": "liste",
            "criteres": [{"nom": c.titre, "points": c.points, "documents": None} for c in liste],
            "nb_candidats": None,
            "message": f"Liste de {len(liste)} critère(s) reconnue (en lignes). Le tableau sera produit "
                       "à part : la grille n'a pas de colonnes « Avis / Note » par candidat à remplir.",
        }
    cellules = cellules_ligne_1(chemin)
    entetes = cellules if len(cellules) >= 2 else []
    if len(cellules) == 1:
        return {
            "type": "inconnu", "criteres": [], "nb_candidats": None,
            "message": f"Grille non reconnue : la ligne 1 ne contient qu'un titre (« {cellules[0]} »), pas "
                       "des critères. Attendu : des colonnes « Avis » / « Note » par candidat, ou une colonne "
                       "« Critère » / « Libellé ». Sinon, choisissez « L'IA propose » ou « Je les saisis ».",
        }
    if entetes:
        return {
            "type": "colonnes",
            "criteres": [{"nom": e, "points": None, "documents": None} for e in entetes],
            "nb_candidats": None,
            "message": f"{len(entetes)} colonne(s) lue(s) en ligne 1, utilisées comme critères.",
        }
    return {
        "type": "inconnu", "criteres": [], "nb_candidats": None,
        "message": "Classeur non reconnu : ni bloc « Avis / Note » par candidat, ni colonne « Critère » / "
                   "« Libellé », ni en-têtes en ligne 1. Choisissez « Je les saisis » pour taper les critères.",
    }


# ─── Évaluation par l'IA ─────────────────────────────────────────────────────


























# ─── Rendu ───────────────────────────────────────────────────────────────────


def remplir_grille(chemin: Path, grille: Grille, groupes: list[dict], classement: dict | None = None) -> bytes:
    """
    Écrit nom / avis / note de chaque candidat dans SON bloc (1ᵉʳ groupe → 1ᵉʳ bloc…).
    `groupes[i]` = {nom, evaluations: {str(ligne): {avis, note}}}. Les cellules à formule
    (note finale) ne sont jamais écrasées ; un nom déjà saisi est conservé, sauf s'il est générique
    (`{{…}}`, « candidat #01 »…). Une ligne « TOTAL … provisoire » sous le bloc reçoit la somme.
    """
    import openpyxl
    from openpyxl.styles import Alignment

    wb = openpyxl.load_workbook(str(chemin))
    ws = wb[grille.feuille]

    for bloc, groupe in zip(blocs_pour_groupes(grille, groupes), groupes):
        if bloc is None:
            continue
        if bloc.nom_cellule:
            cellule = ws[bloc.nom_cellule]
            actuel = cellule.value
            if actuel is None or (isinstance(actuel, str) and (
                    _PLACEHOLDER.search(actuel) or not actuel.strip() or _NOM_GENERIQUE.match(_norm(actuel)))):
                cellule.value = groupe.get("nom", "")
        _total_provisoire(ws, grille, bloc)

        evaluations = groupe.get("evaluations") or {}
        for critere in grille.criteres:
            ev = evaluations.get(str(critere.ligne))
            if not ev:
                continue
            c_avis = ws.cell(row=critere.ligne, column=bloc.col_avis)
            if not (isinstance(c_avis.value, str) and c_avis.value.startswith("=")):
                c_avis.value = ev.get("avis")
                c_avis.alignment = Alignment(vertical="top", wrap_text=True)
            if bloc.col_note and ev.get("note") is not None:
                c_note = ws.cell(row=critere.ligne_note or critere.ligne, column=bloc.col_note)
                if not (isinstance(c_note.value, str) and c_note.value.startswith("=")):
                    c_note.value = ev["note"]

    # Classement (formules vers les cases de notes) et fiches : des feuilles EN PLUS, la grille
    # elle-même reste intacte.
    from services.classement import ajouter_feuille_classement
    from services.fiches_candidats import ajouter_feuille_fiches
    ajouter_feuille_classement(wb, classement, grille.to_dict(), groupes, blocs_pour_groupes(grille, groupes))
    ajouter_feuille_fiches(wb, groupes)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _total_provisoire(ws, grille: Grille, bloc: Bloc) -> None:
    """
    Sous les critères, une ligne dont la colonne « Avis » du bloc dit « TOTAL … provisoire » (ou
    « TOTAL » seul) reçoit, dans la colonne « Note », la SOMME des notes du bloc — en formule, pour
    rester juste si la commission corrige une note. Un total « final / recalculé » est laissé à la
    commission ; une cellule déjà remplie n'est jamais écrasée. (Grille MA26041, 11/10/2026.)
    """
    if not bloc.col_note or not grille.criteres:
        return
    premiere = min(c.ligne for c in grille.criteres)
    derniere = max(c.ligne for c in grille.criteres)
    lettre = ws.cell(row=premiere, column=bloc.col_note).column_letter
    for r in range(derniere + 1, min(derniere + 6, ws.max_row) + 1):
        libelle = _norm(ws.cell(row=r, column=bloc.col_avis).value)
        if not libelle.startswith("total") or any(x in libelle for x in ("final", "recalcul")):
            continue
        cible = ws.cell(row=r, column=bloc.col_note)
        if cible.value in (None, ""):
            cible.value = f"=SUM({lettre}{premiere}:{lettre}{derniere})"
        return


def valeur_lisible(avis: str, note: float | None, note_max: float = NOTE_MAX_DEFAUT) -> str:
    """Cellule des rendus Markdown / PDF / Word : la note d'abord, puis l'avis."""
    if note is None:
        return avis
    return f"{note:g}/{note_max:g} — {avis}"


# ⚠️ PIÈGE POUR LES TESTS : patcher `services.grille_analyse.evaluer_critere` (ou tout autre nom ci-dessous)
# n'atteint PAS les appelants de `grille_evaluation` : ils lisent leurs noms dans CE module-là. Patcher
# `services.grille_evaluation.<nom>`.
# Évaluation par l'IA : déplacée dans `services/grille_evaluation.py` (étape 14 bis, plafond de 800 lignes).
# Les anciens noms restent lisibles ici ; import paresseux (grille_evaluation importe ce module).
_DEPLACES = ("_mots_cles", "_ordonner_documents", "_contexte", "passages_pertinents", "_NOTE_TEXTE",
             "_NOTE_EN_TETE", "_nombre", "_note", "_note_depuis_avis", "_nettoyer_avis", "_lire_reponse",
             "evaluer_critere", "exigences_marche")


def __getattr__(nom: str):
    if nom in _DEPLACES:
        from services import grille_evaluation
        return getattr(grille_evaluation, nom)
    raise AttributeError(f"module {__name__!r} has no attribute {nom!r}")
