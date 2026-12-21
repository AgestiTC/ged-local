"""
La fiche de réunion en PDF : en-tête, chiffres clés, thèmes, décisions, interlocuteurs, transcription — à l'image des
comptes rendus de Plaud. Tout le texte vient de la base et de l'IA : échappé, et WeasyPrint ne lit aucune ressource.
"""

from __future__ import annotations

import html
from datetime import datetime

from models.plaud import PlaudEnregistrement
from services import pdf_securite
from services.plaud import documents, locuteurs, synthese

_CSS = """
@page { size: A4; margin: 16mm 15mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font-size: 8pt; color: #9ca3af; } }
body { font-family: "DejaVu Sans", "Liberation Sans", sans-serif; font-size: 9.5pt; line-height: 1.45; color: #1f2937; }
h1 { font-size: 17pt; margin: 0 0 2pt; color: #111827; }
h2 { font-size: 12pt; margin: 14pt 0 6pt; color: #0f766e; border-bottom: 1px solid #ccfbf1; padding-bottom: 2pt; page-break-after: avoid; }
.meta { font-size: 8.5pt; color: #6b7280; margin-bottom: 10pt; }
.accroche { background: #f0fdfa; border-left: 3px solid #14b8a6; padding: 6pt 9pt; margin: 8pt 0 10pt; font-size: 10pt; }
.tuiles { margin: 0 -3pt; }
.tuile { display: inline-block; vertical-align: top; width: 30%; box-sizing: border-box; margin: 3pt; padding: 7pt 9pt;
         border: 1px solid #e5e7eb; border-radius: 6pt; background: #fafafa; page-break-inside: avoid; }
.tuile .l { font-size: 8pt; color: #6b7280; text-transform: uppercase; letter-spacing: .04em; }
.tuile .v { font-size: 16pt; font-weight: 700; color: #0f766e; margin: 2pt 0; }
.tuile .d { font-size: 8pt; color: #4b5563; }
ul { margin: 2pt 0 6pt; padding-left: 14pt; } li { margin: 2pt 0; page-break-inside: avoid; }
.r { font-size: 7pt; color: #0f766e; background: #ccfbf1; border-radius: 6pt; padding: 0 4pt; margin-left: 2pt; vertical-align: super; }
.doute { font-size: 7.5pt; color: #b45309; background: #fef3c7; border-radius: 3pt; padding: 0 3pt; margin-left: 3pt; }
.qui { color: #0f766e; font-weight: 600; }
.p { margin: 0 0 4pt; } .p .n { font-size: 7pt; color: #9ca3af; margin-right: 4pt; }
.note { font-size: 8pt; color: #6b7280; margin-top: 10pt; }
"""


def _e(v: object) -> str:
    return html.escape(str(v or ""))


def _renvois(x: dict) -> str:
    return "".join(f'<span class="r">{n}</span>' for n in x.get("renvois") or [])


def _doute(x: dict) -> str:
    return "" if x.get("verifie", True) else '<span class="doute">chiffre à vérifier</span>'


def _synthese_html(s: dict) -> str:
    blocs = []
    if s.get("accroche"):
        blocs.append(f'<p class="accroche">{_e(s["accroche"])}{_doute({"verifie": s.get("accroche_verifiee", True)})}</p>')
    if s.get("indicateurs"):
        blocs.append("<h2>Chiffres clés</h2><div class=\"tuiles\">" + "".join(
            f'<div class="tuile"><div class="l">{_e(i["libelle"])}</div><div class="v">{_e(i["valeur"])}</div>'
            f'<div class="d">{_e(i["detail"])}{_renvois(i)}{_doute(i)}</div></div>' for i in s["indicateurs"]) + "</div>")
    for sec in s.get("sections", []):
        blocs.append(f"<h2>{_e(sec['titre'])}</h2><ul>" + "".join(
            "<li>" + (f"<strong>{_e(p['titre'])}</strong> : " if p.get("titre") else "") + _e(p["texte"]) + _renvois(p) + _doute(p)
            + "</li>" for p in sec["points"]) + "</ul>")
    if s.get("decisions"):
        blocs.append("<h2>Décisions et suites</h2><ul>" + "".join(
            f"<li>{_e(d['texte'])}{_renvois(d)}{_doute(d)}</li>" for d in s["decisions"]) + "</ul>")
    return "".join(blocs)


def html_fiche(e: PlaudEnregistrement, actions: list[str]) -> str:
    noms = e.locuteurs or {}
    d = documents.a_paris(e.enregistre_le)
    meta = [f"Enregistré le {d:%d/%m/%Y à %H:%M}" if d else "", f"Durée : {documents.duree_lisible(e.duree_ms)}",
            f"Appareil : {e.appareil}" if e.appareil else ""]
    parts = [f"<h1>{_e(e.titre)}</h1><p class=\"meta\">{_e(' · '.join(m for m in meta if m))}</p>"]
    s = synthese.nommee(e.synthese, noms) if synthese.a_jour(e) else None
    if s:
        parts.append(_synthese_html(s))
    elif e.resume:
        parts.append(f"<h2>Résumé</h2><p>{_e(locuteurs.nommer_prose(e.resume, noms))}</p>")
    for titre, liste in (("Points clés", e.points_cles or []), ("Actions", actions)):
        if liste and not (s and titre == "Points clés"):
            parts.append(f"<h2>{titre}</h2><ul>" + "".join(f"<li>{_e(locuteurs.nommer_prose(x, noms))}</li>" for x in liste) + "</ul>")
    presents = locuteurs.lister(e.transcription)
    if presents:
        parts.append("<h2>Interlocuteurs</h2><ul>" + "".join(
            f"<li><span class=\"qui\">{_e(noms.get(x['cle'], x['cle']))}</span> — {x['prises']} prise(s) de parole</li>"
            for x in presents) + "</ul>")
    if e.transcription:
        passages = locuteurs.passages(e.transcription)
        parts.append("<h2>Transcription</h2>" + "".join(
            f'<p class="p"><span class="n">{i}</span>' + (f'<span class="qui">{_e(noms.get(p["cle"], p["cle"]))}</span> : ' if p["cle"] else "")
            + _e(p["texte"]) + "</p>" for i, p in enumerate(passages, 1)))
        origine = documents.ORIGINES.get(e.origine_texte or "", "origine inconnue")
        parts.append(f'<p class="note">Transcription automatique ({_e(origine)})'
                     + (f" ; synthèse par {_e(s['modele'])}" if s and s.get("modele") else "")
                     + f". Les numéros renvoient aux passages. Fiche produite par Matothèque le {datetime.now():%d/%m/%Y}.</p>")
    return f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{_e(e.titre)}</title><style>{_CSS}</style></head><body>{"".join(parts)}</body></html>'


def rendre(e: PlaudEnregistrement, actions: list[str]) -> bytes:
    """Bloquant (WeasyPrint) : à appeler dans un thread."""
    from weasyprint import HTML
    return HTML(string=html_fiche(e, actions), url_fetcher=pdf_securite.url_fetcher_data_seulement).write_pdf()
