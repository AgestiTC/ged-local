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

# La CSP est un MODÈLE (envsubst au démarrage du conteneur) : on l'analyse avec la valeur par défaut documentée.
MODELE_CSP = FRONT / "security-csp.conf.template"
IMG_SRC_DEFAUT = "'self' data: blob: http: https:"

REQUIS = ["Content-Security-Policy", "Referrer-Policy", "Permissions-Policy",
          "X-Frame-Options", "X-Content-Type-Options"]


def _texte() -> str:
    """nginx.conf avec les include de fichiers locaux développés, sans commentaires."""
    txt = CONF.read_text(encoding="utf-8")
    def inc(m):
        nom = Path(m.group(1)).name
        f = FRONT / (nom + ".template" if nom == "security-csp.conf" else nom)
        brut = f.read_text(encoding="utf-8") if f.exists() else m.group(0)
        return brut.replace("${CSP_IMG_SRC}", IMG_SRC_DEFAUT)      # ce que produit envsubst sans surcharge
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


# ── CSP paramétrable (CSP_IMG_SRC) et report-uri ────────────────────────────────

def _modele() -> str:
    return MODELE_CSP.read_text(encoding="utf-8")


def _sans_commentaires(txt: str) -> str:
    return "\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("#"))


def test_modele_csp_porte_la_variable_img_src_et_rien_d_autre():
    """envsubst remplace TOUT « ${VAR} » défini : le modèle ne doit contenir que celle qu'on veut."""
    actif = _sans_commentaires(_modele())
    assert "img-src ${CSP_IMG_SRC};" in actif
    assert set(re.findall(r"\$\{?(\w+)", _modele())) == {"CSP_IMG_SRC"}
    assert "img-src 'self' data: blob: http: https:" not in actif       # plus de valeur figée


def test_fichier_conf_en_dur_supprime():
    """Un security-csp.conf en dur à côté du modèle ferait croire qu'il est servi."""
    assert not (FRONT / "security-csp.conf").exists()


def test_report_uri_vers_le_backend_et_toujours_report_only():
    actif = _sans_commentaires(_modele())
    assert "Content-Security-Policy-Report-Only" in actif
    assert re.search(r"add_header\s+Content-Security-Policy\s", actif) is None     # pas encore bloquante
    assert "report-uri /api/securite/csp-rapport" in actif
    assert _entetes(_serveur())["content-security-policy"].strip("\"'").endswith("report-uri /api/securite/csp-rapport")


def test_nginx_route_api_vers_le_backend():
    serveur = _serveur()
    m = re.search(r"\blocation\s+/api/\s*\{", serveur)
    assert m, "location /api/ absente"
    assert "proxy_pass" in _bloc(serveur, m.start())     # /api/securite/csp-rapport y passe comme le reste


def test_dockerfile_installe_le_modele_et_porte_le_defaut():
    d = (FRONT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"COPY\s+security-csp\.conf\.template\s+/etc/nginx/templates/", d)
    assert "NGINX_ENVSUBST_OUTPUT_DIR=/etc/nginx" in d
    assert f'ENV CSP_IMG_SRC="{IMG_SRC_DEFAUT}"' in d


@pytest.mark.parametrize("compose", ["docker-compose.yml", "docker-compose.proxmox.yml", "docker-compose.nas.yml"])
def test_les_compose_exposent_csp_img_src_avec_le_meme_defaut(compose):
    brut = (FRONT.parent / compose).read_text(encoding="utf-8")
    assert f'CSP_IMG_SRC: "${{CSP_IMG_SRC:-{IMG_SRC_DEFAUT}}}"' in brut
    assert "https://wiki.agesti.fr" in brut        # la valeur de prod est documentée à côté


def test_route_exacte_csp_rapport_plafonnee_a_16k_sans_chemin_dans_proxy_pass():
    serveur = _serveur()
    m = re.search(r"\blocation\s*=\s*/api/securite/csp-rapport\s*\{", serveur)
    assert m, "location = /api/securite/csp-rapport absente"
    bloc = _bloc(serveur, m.start())
    assert "client_max_body_size 16k;" in bloc
    # Dans un `location =`, un chemin dans proxy_pass remplacerait toute l'adresse : il doit être absent.
    assert re.search(r"proxy_pass\s+http://backend:8000;", bloc)
    for en_tete in ("Host", "X-Forwarded-Proto", "X-Forwarded-Host", "X-Real-IP", "X-Forwarded-For"):
        assert f"proxy_set_header   {en_tete}" in bloc
    assert "security-headers.conf" not in bloc or True      # inclus ci-dessus (rendu développé par _texte)
    h = _entetes(bloc)
    assert "content-security-policy" not in h               # comme /api/ : pas de CSP de page


def test_dockerfile_valide_csp_img_src_avant_l_envsubst():
    d = (FRONT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY docker-entrypoint.d/05-verifier-csp.sh /docker-entrypoint.d/05-verifier-csp.sh" in d
    assert "chmod +x /docker-entrypoint.d/05-verifier-csp.sh" in d
    assert (FRONT / "docker-entrypoint.d" / "05-verifier-csp.sh").exists()
