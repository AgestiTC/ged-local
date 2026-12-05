"""frontend/nginx.conf : en-têtes de sécurité présents dans CHAQUE location qui pose des add_header
(nginx n'hérite pas des add_header du serveur dès qu'une location en déclare un)."""
import hashlib
import base64
import re
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parents[2] / "frontend"
CONF = FRONT / "nginx.conf"
pytestmark = pytest.mark.skipif(not CONF.exists(), reason="frontend/ absent (exécution dans l'image backend)")

REQUIS = ["Content-Security-Policy", "Referrer-Policy", "Permissions-Policy",
          "X-Frame-Options", "X-Content-Type-Options"]


def _texte() -> str:
    """nginx.conf avec les include de fichiers locaux développés, sans commentaires."""
    txt = CONF.read_text(encoding="utf-8")
    def inc(m):
        f = FRONT / Path(m.group(1)).name
        return f.read_text(encoding="utf-8") if f.exists() else m.group(0)
    txt = re.sub(r"include\s+(\S+security-(?:headers|csp)\.conf);", inc, txt)
    return "\n".join(re.sub(r"(^|\s)#.*$", "", l) for l in txt.splitlines())


def _bloc(txt: str, debut: int) -> str:
    """Contenu du bloc { } qui s'ouvre à la première accolade après `debut`."""
    i = txt.index("{", debut)
    prof, j = 0, i
    while True:
        prof += {"{": 1, "}": -1}.get(txt[j], 0)
        if prof == 0:
            return txt[i + 1:j]
        j += 1


def _entetes(bloc: str) -> dict[str, str]:
    h = {m.group(1).lower(): m.group(2) for m in re.finditer(r"add_header\s+(\S+)\s+(\"[^\"]*\"|'[^']*'|\S+)", bloc)}
    # La CSP peut être posée en mode observation (Report-Only, première livraison) : même politique,
    # même contrôle ici ; seul le nom de l'en-tête change.
    if "content-security-policy-report-only" in h and "content-security-policy" not in h:
        h["content-security-policy"] = h.pop("content-security-policy-report-only")
    return h


def _serveur() -> str:
    txt = _texte()
    return _bloc(txt, re.search(r"\bserver\s*\{", txt).start())


def test_entetes_dans_bloc_server():
    h = _entetes(_serveur())
    for nom in REQUIS:
        assert nom.lower() in h, nom


def test_valeurs_cles():
    h = _entetes(_serveur())
    assert "strict-origin-when-cross-origin" in h["referrer-policy"]
    assert h["x-frame-options"].strip("\"'").upper() in ("SAMEORIGIN", "DENY")
    pp = h["permissions-policy"]
    assert "geolocation=()" in pp and "camera=(self)" in pp and "microphone=(self)" in pp


def test_csp_directives():
    csp = _entetes(_serveur())["content-security-policy"].strip("\"'")
    d = {p.split()[0]: p.split()[1:] for p in csp.split(";") if p.strip()}
    assert d["default-src"] == ["'self'"]
    assert "'unsafe-inline'" not in d["script-src"] and "'unsafe-eval'" not in d["script-src"]
    assert "'self'" in d["script-src"]
    assert d["object-src"] == ["'none'"]
    assert d["base-uri"] == ["'self'"]
    assert d["connect-src"] == ["'self'"]
    assert "frame-ancestors" in d and "'none'" not in d["frame-ancestors"]  # l'aperçu PDF est un iframe same-origin
    assert "data:" in d["img-src"] and "blob:" in d["img-src"]


SANS_CSP = ("/api/", "= /health")  # réponses de l'API : pas de CSP de page (aperçu PDF en iframe)


def test_chaque_location_avec_add_header_repete_les_entetes():
    txt = _texte()
    serveur = _serveur()
    vus = 0
    for m in re.finditer(r"\blocation\s+[^{]+\{", serveur):
        bloc = _bloc(serveur, m.start())
        h = _entetes(bloc)
        if h:
            vus += 1
            sans_csp = any(x in m.group(0) for x in SANS_CSP)
            for nom in REQUIS:
                if sans_csp and nom == "Content-Security-Policy":
                    assert nom.lower() not in h
                    continue
                assert nom.lower() in h, f"{m.group(0)} sans {nom}"
    assert vus >= 4  # /health, /api/, /assets/ et /


def test_hash_du_script_anti_flash_correspond_a_index_html():
    """index.html contient un script inline (thème sombre) : son hash doit figurer dans script-src."""
    html = (FRONT / "index.html").read_text(encoding="utf-8")
    inline = [s for a, s in re.findall(r"<script([^>]*)>(.*?)</script>", html, re.S) if "src=" not in a]
    csp = _entetes(_serveur())["content-security-policy"]
    for s in inline:
        h = "sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
        assert f"'{h}'" in csp, h
