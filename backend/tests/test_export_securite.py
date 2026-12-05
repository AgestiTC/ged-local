"""
Export PDF : le Markdown vient d'une IA qui a lu des documents non fiables — c'est une DONNÉE.

Plan docs/plan-coherence-structure-2026-12.md, étape 1. WeasyPrint n'est pas installé partout :
l'assainissement et le `url_fetcher` sont des fonctions pures (`services/pdf_securite.py`), et le
rendu de bout en bout se teste avec `HTML` simulé.
"""
import sys
import types
from unittest.mock import MagicMock

import pytest

from services import export_service, pdf_securite


class TestUrlFetcher:
    @pytest.mark.parametrize("url", [
        "file:///etc/hostname", "http://192.168.42.1/x.png", "https://exemple.test/a.png",
        "ftp://h/x", "//h/x", "/etc/passwd", "relatif.png", "FILE:///etc/passwd",
    ])
    def test_refuse_tout_sauf_data(self, url):
        with pytest.raises(pdf_securite.RessourceRefusee):
            pdf_securite.url_fetcher_data_seulement(url)

    def test_accepte_data(self):
        res = pdf_securite.url_fetcher_data_seulement("data:text/plain;base64,aGVsbG8=")
        assert res["string"] == b"hello"

    def test_accepte_data_majuscules(self):
        res = pdf_securite.url_fetcher_data_seulement("DATA:text/plain;base64,aGVsbG8=")
        assert res["string"] == b"hello"


class TestAssainir:
    def test_img_file_retire(self):
        sortie = pdf_securite.assainir_html('<p>a</p><img src="file:///etc/hostname">')
        assert "file:" not in sortie and "etc/hostname" not in sortie

    def test_img_http_retire_img_data_gardee(self):
        assert "http" not in pdf_securite.assainir_html('<img src="http://x.test/a.png">')
        assert 'src="data:image/png;base64,AAAA"' in pdf_securite.assainir_html(
            '<img src="data:image/png;base64,AAAA">')

    def test_link_et_balises_actives_retires(self):
        html = ('<link rel="attachment" href="file:///etc/passwd"><script>alert(1)</script>'
                '<iframe src="file:///x"></iframe><object data="file:///x"></object>'
                '<embed src="file:///x"><style>@import url(file:///x)</style><p>ok</p>')
        sortie = pdf_securite.assainir_html(html)
        for interdit in ("<link", "<script", "<iframe", "<object", "<embed", "<style", "file:", "alert"):
            assert interdit not in sortie
        assert "<p>ok</p>" in sortie

    def test_lien_http_garde_autres_schemas_retires(self):
        sortie = pdf_securite.assainir_html(
            '<a href="https://ex.test/p">a</a><a href="file:///etc/passwd">b</a>'
            '<a href="javascript:alert(1)">c</a><a href="data:text/html,x">d</a>')
        assert 'href="https://ex.test/p"' in sortie
        assert "file:" not in sortie and "javascript" not in sortie and "data:" not in sortie

    def test_attribut_style_retire(self):
        sortie = pdf_securite.assainir_html('<p style="background:url(file:///x)">t</p>')
        assert "style" not in sortie and "file:" not in sortie

    def test_markdown_courant_conserve(self):
        import markdown
        md = ("# T\n\n**gras** *it*\n\n- a\n- b\n\n| h1 | h2 |\n|---|---|\n| 1 | 2 |\n\n"
              "```python\nx = 1\n```\n\n> cit\n\n---\n")
        html = markdown.markdown(md, extensions=["tables", "fenced_code", "nl2br", "sane_lists"])
        sortie = pdf_securite.assainir_html(html)
        for balise in ("<h1>", "<strong>", "<em>", "<ul>", "<li>", "<table>", "<th>", "<td>",
                       "<pre>", "<code", "<blockquote>", "<hr>"):
            assert balise in sortie

    def test_vide_et_none(self):
        assert pdf_securite.assainir_html("") == ""
        assert pdf_securite.assainir_html(None) == ""


class TestTitre:
    def test_html_echappe(self):
        doc = export_service._html_document("<script>alert(1)</script>", "<p>x</p>")
        assert "<script>" not in doc
        assert "&lt;script&gt;" in doc

    def test_css_ne_peut_pas_etre_ferme(self):
        doc = export_service._html_document('"; } </style><script>x</script>', "<p>x</p>")
        assert "</style><script>" not in doc and "<script>" not in doc
        assert doc.count("</style>") == 1

    def test_titre_css_sans_guillemet_ni_antislash_ni_saut(self):
        court = pdf_securite.titre_pour_css('a"b\c\nd<e>')
        assert not any(c in court for c in '"\\n<>')

    def test_titre_vide_ou_none(self):
        assert "Rapport" in export_service._html_document(None, "<p>x</p>")


class TestRendu:
    def _faux_weasyprint(self, monkeypatch):
        capture = {}

        class FauxHTML:
            def __init__(self, **kw):
                capture.update(kw)

            def write_pdf(self, *a, **k):
                return b"%PDF-fake"

        monkeypatch.setitem(sys.modules, "weasyprint", types.SimpleNamespace(HTML=FauxHTML))
        return capture

    def test_rendre_pdf_sans_ressource_ni_exception(self, monkeypatch):
        capture = self._faux_weasyprint(monkeypatch)
        md = ('# T\n\n<img src="file:///etc/hostname">\n\n'
              '<link rel="attachment" href="file:///etc/passwd">\n\ntexte')
        pdf = export_service.rendre_pdf(md, "<script>x</script>")
        assert pdf == b"%PDF-fake"
        assert "file:" not in capture["string"] and "<script>" not in capture["string"]
        assert capture["url_fetcher"] is pdf_securite.url_fetcher_data_seulement

    @pytest.mark.asyncio
    async def test_to_pdf_utilise_aussi_les_garde_fous(self, monkeypatch, tmp_path):
        capture = self._faux_weasyprint(monkeypatch)
        svc = export_service.ExportService(str(tmp_path))
        # le faux write_pdf n'écrit rien : on simule le fichier pour le `stat()` final
        orig = sys.modules["weasyprint"].HTML
        def ecrit(self, cible=None, *a, **k):
            open(cible, "wb").write(b"%PDF")
        orig.write_pdf = ecrit
        await svc.to_pdf('<img src="file:///etc/hostname">', "<b>t</b>")
        assert "file:" not in capture["string"] and "<title>&lt;b&gt;" in capture["string"]
        assert capture["url_fetcher"] is pdf_securite.url_fetcher_data_seulement


try:
    import weasyprint as _weasyprint_reel   # noqa: F401
    _WEASYPRINT = True
except Exception:   # absent ou bibliothèques système manquantes
    _WEASYPRINT = False


@pytest.mark.skipif(not _WEASYPRINT, reason="weasyprint absent (tourne dans le conteneur CI)")
def test_rendu_reel_sans_la_ressource_locale():
    """Rendu RÉEL : un `<img src=file://…>` et un `<link rel=attachment>` ne font ni exception ni fuite."""
    md = ('# Titre\n\n<img src="file:///etc/hostname">\n\n'
          '<link rel="attachment" href="file:///etc/hostname">\n\nTexte.')
    pdf = export_service.rendre_pdf(md, "<script>x</script>")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 500


def test_data_trop_volumineux_refuse():
    gros = "data:text/plain;base64," + "A" * (pdf_securite.DATA_MAX_OCTETS + 1)
    with pytest.raises(pdf_securite.RessourceRefusee):
        pdf_securite.url_fetcher_data_seulement(gros)


def test_le_gabarit_html_n_injecte_pas_le_titre_dans_le_css():
    """Relecture sécurité : le titre n'est échappé qu'en HTML dans HTML_TEMPLATE ; il ne doit donc
    jamais apparaître dans une règle CSS (content: "{title}"), où html.escape ne protège pas."""
    from services import export_service
    gabarit = export_service.HTML_TEMPLATE
    debut, fin = gabarit.find("<style"), gabarit.find("</style>")
    assert debut != -1 and fin != -1
    assert "{title}" not in gabarit[debut:fin]
