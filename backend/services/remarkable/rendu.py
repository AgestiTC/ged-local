"""
Des pages reMarkable vers un PDF : les traits dessinés, par-dessus la page d'origine pour un PDF annoté.

Deux PDF par note : `rendu.pdf` (les pages, sans plus) et le document de la GED, le même avec la
transcription en COUCHE TEXTE INVISIBLE, page par page. Le fichier rangé sur le NAS reste ainsi
cherchable partout (Tika, lecteur PDF), sans dépendre de la base de Matothèque.

Le gabarit de la tablette (lignes, carreaux) n'est pas dessiné : il gêne la lecture par l'IA.
"""

from __future__ import annotations

from pathlib import Path

from services.remarkable.traits import HAUTEUR, LARGEUR, PageLue

ECHELLE = 72 / 226      # l'écran fait 226 points par pouce
HAUTEUR_MAX = 14_000    # une page défilée à l'infini reste une page PDF valide
_POLICES = {2: (46, "hebo"), 3: (28, "hebo")}


def _cadre(lue: PageLue) -> tuple[float, float, float, float]:
    """La page, agrandie si on a écrit hors de l'écran (défilement)."""
    xs = [x for t in lue.traits for x, _ in t.points]
    ys = [y for t in lue.traits for _, y in t.points] + [li.y + 40 for li in lue.lignes]
    return (min([0.0, *(x - 20 for x in xs)]), min([0.0, *(y - 20 for y in ys)]),
            max([float(LARGEUR), *(x + 20 for x in xs)]), min(HAUTEUR_MAX, max([float(HAUTEUR), *(y + 20 for y in ys)])))


def ajouter_page(pdf, lue: PageLue, fond=None, page_fond: int | None = None) -> None:
    """Dessine une page. `fond` : PDF d'origine (pymupdf) et numéro de sa page."""
    import fitz

    x0, y0, x1, y1 = _cadre(lue)
    page = pdf.new_page(width=(x1 - x0) * ECHELLE, height=(y1 - y0) * ECHELLE)

    def pt(x: float, y: float):
        return fitz.Point((x - x0) * ECHELLE, (y - y0) * ECHELLE)

    if fond is not None and page_fond is not None and 0 <= page_fond < fond.page_count:
        # Comme sur la tablette : la page entière, centrée, en haut de l'écran.
        r = fond[page_fond].rect
        k = min(LARGEUR / r.width, HAUTEUR / r.height)
        gauche = (LARGEUR - r.width * k) / 2
        page.show_pdf_page(fitz.Rect(pt(gauche, 0), pt(gauche + r.width * k, r.height * k)), fond, page_fond)
    for li in lue.lignes:
        taille, police = _POLICES.get(li.style, (28, "helv"))
        zone = fitz.Rect(pt(li.x, li.y - taille), pt(max(li.x + 200, x1 - 60), y1))
        page.insert_textbox(zone, li.texte, fontsize=taille * ECHELLE * 1.3, fontname=police)
    # Les surligneurs d'abord : ils passent SOUS l'encre.
    for t in sorted(lue.traits, key=lambda t: t.opacite):
        forme = page.new_shape()
        pts = [pt(x, y) for x, y in t.points]
        if len(pts) == 1:
            pts.append(pts[0] + (0.01, 0))
        forme.draw_polyline(pts)
        forme.finish(color=t.couleur, width=t.largeur * ECHELLE, lineCap=1, lineJoin=1, closePath=False,
                     stroke_opacity=t.opacite)
        forme.commit()


def ecrire_rendu(pages: list[tuple[PageLue, int | None]], sortie: Path, source: Path | None = None) -> int:
    """`pages` = (page lue, numéro de la page d'origine ou None) → un PDF. Rend le nombre de pages."""
    import fitz

    fond = fitz.open(str(source)) if source is not None and source.exists() else None
    pdf = fitz.open()
    try:
        for lue, n in pages:
            ajouter_page(pdf, lue, fond, n)
        if not pdf.page_count:
            pdf.new_page(width=LARGEUR * ECHELLE, height=HAUTEUR * ECHELLE)
        _enregistrer(pdf, sortie)
        return pdf.page_count
    finally:
        pdf.close()
        if fond is not None:
            fond.close()


def _enregistrer(pdf, sortie: Path) -> None:
    """Écrit à côté puis remplace : un lecteur ne voit jamais un PDF à moitié écrit."""
    sortie.parent.mkdir(parents=True, exist_ok=True)
    provisoire = sortie.with_name(sortie.name + ".tmp")
    pdf.save(str(provisoire), garbage=3, deflate=True)
    provisoire.replace(sortie)


def textes_imprimes(source: Path, pages: list[int | None]) -> list[str | None]:
    """Le texte déjà présent dans un PDF, par page ; None pour une page ajoutée sur la tablette."""
    import fitz

    with fitz.open(str(source)) as pdf:
        return [pdf[n].get_text().strip() if n is not None and n < pdf.page_count else None for n in pages]


def image_page(chemin: Path, numero: int, dpi: int = 130) -> bytes | None:
    """La page `numero` (1 = première) en PNG ; None si elle n'existe pas."""
    import fitz

    with fitz.open(str(chemin)) as pdf:
        if not 1 <= numero <= pdf.page_count:
            return None
        page = pdf[numero - 1]
        # Une page défilée très longue reste lisible sans produire une image démesurée.
        return page.get_pixmap(dpi=max(40, min(dpi, int(4000 * 72 / max(page.rect.height, 1))))).tobytes("png")


def ecrire_document(rendu: Path, textes: list[str], sortie: Path, titre: str) -> None:
    """Le PDF de la GED : le rendu, et la transcription en couche invisible sous chaque page."""
    import fitz

    with fitz.open(str(rendu)) as pdf:
        for i, texte in enumerate(textes[:pdf.page_count]):
            texte = texte.replace("\x00", "").strip()
            if not texte:
                continue
            page = pdf[i]
            zone = page.rect + (20, 20, -20, -20)
            for taille in (9, 6, 4, 2, 1):   # jusqu'à ce que toute la page tienne
                if page.insert_textbox(zone, texte, fontsize=taille, fontname="helv", render_mode=3) >= 0:
                    break
        pdf.set_metadata({"title": titre, "producer": "Matothèque"})
        _enregistrer(pdf, sortie)
