"""
Tests — POST /api/securite/csp-rapport (étape 3 bis) : réception SANS session des rapports de violation de CSP.
Seuls cinq champs sont journalisés ; corps ≤ 8 Ko ; 60 rapports/min/processus ; réponse 204.
"""

import json

import pytest

from routers import securite

CSP = "application/csp-report"
RJSON = "application/reports+json"


@pytest.fixture(autouse=True)
def limiteur_remis_a_zero():
    securite._fenetre.update(debut=0.0, compte=0)
    yield
    securite._fenetre.update(debut=0.0, compte=0)


@pytest.fixture
def journal(monkeypatch):
    evenements = []
    monkeypatch.setattr(securite.log, "warning", lambda ev, **kw: evenements.append((ev, kw)))
    return evenements


def _rapport(**plus):
    r = {"document-uri": "https://ged.exemple.test/ged/doc?token=SECRET#frag",
         "violated-directive": "img-src 'self'", "effective-directive": "img-src",
         "blocked-uri": "https://cdn.exemple.test/a.png", "source-file": "https://ged.exemple.test/assets/app.js?v=1",
         "line-number": 42, "column-number": 7, "status-code": 200, "script-sample": "alert('secret')",
         "original-policy": "default-src 'self'", "referrer": "https://autre.exemple.test/", "disposition": "report"}
    r.update(plus)
    return {"csp-report": r}


async def _poster(client, corps, type_mime=CSP, **kw):
    contenu = corps if isinstance(corps, (bytes, str)) else json.dumps(corps)
    return await client.post("/api/securite/csp-rapport", content=contenu, headers={"Content-Type": type_mime}, **kw)


@pytest.mark.asyncio
async def test_204_et_cinq_champs_seulement(client, journal):
    r = await _poster(client, _rapport())
    assert r.status_code == 204 and r.content == b""
    assert journal == [("csp_violation", {
        "document_uri": "/ged/doc", "violated_directive": "img-src 'self'",
        "blocked_uri": "https://cdn.exemple.test/a.png", "source_file": "/assets/app.js", "line_number": 42})]
    texte = repr(journal)
    for interdit in ("SECRET", "script-sample", "alert", "referrer", "original-policy", "cookie"):
        assert interdit not in texte


@pytest.mark.asyncio
async def test_blocked_uri_tronque_a_200_caracteres(client, journal):
    await _poster(client, _rapport(**{"blocked-uri": "https://cdn.exemple.test/" + "A" * 5000}))
    assert len(journal[0][1]["blocked_uri"]) == 200


@pytest.mark.asyncio
async def test_format_reporting_api(client, journal):
    corps = [{"type": "csp-violation", "url": "https://ged.exemple.test/x", "body": {
        "documentURL": "https://ged.exemple.test/mails?q=1", "effectiveDirective": "script-src-elem",
        "blockedURL": "inline", "sourceFile": None, "lineNumber": 3, "sample": "secret", "originalPolicy": "x"}},
        {"type": "deprecation", "body": {"id": "x"}}]
    r = await _poster(client, corps, RJSON)
    assert r.status_code == 204
    assert journal == [("csp_violation", {"document_uri": "/mails", "violated_directive": "script-src-elem",
                                          "blocked_uri": "inline", "source_file": "", "line_number": 3})]


@pytest.mark.asyncio
async def test_accessible_sans_session_meme_si_l_authentification_est_active(client, journal):
    from services import runtime_config
    runtime_config._overrides["auth_active"] = "true"
    r = await _poster(client, _rapport())
    assert r.status_code == 204 and len(journal) == 1


@pytest.mark.asyncio
async def test_type_de_contenu_refuse(client, journal):
    assert (await _poster(client, _rapport(), "application/json")).status_code == 415
    assert (await _poster(client, _rapport(), "text/plain")).status_code == 415
    assert journal == []


@pytest.mark.asyncio
async def test_corps_de_plus_de_8_ko_refuse(client, journal):
    r = await _poster(client, _rapport(**{"blocked-uri": "x" * 9000}))
    assert r.status_code == 413
    assert journal == []


@pytest.mark.asyncio
async def test_corps_juste_sous_la_limite_accepte(client, journal):
    base = json.dumps(_rapport(**{"script-sample": ""}))
    corps = _rapport(**{"script-sample": "y" * (8192 - len(base) - 10)})
    assert len(json.dumps(corps).encode()) <= 8192
    assert (await _poster(client, corps)).status_code == 204


@pytest.mark.asyncio
@pytest.mark.parametrize("corps", [b"pas du json", b"{", b'"texte"', b"[1,2]", b'{"csp-report": 3}', b"null", b""])
async def test_corps_invalide_ne_journalise_rien(client, journal, corps):
    r = await _poster(client, corps)
    assert r.status_code in (204, 400)
    assert journal == []


@pytest.mark.asyncio
async def test_limite_60_par_minute_puis_204_sans_journal(client, journal):
    for _ in range(60):
        assert (await _poster(client, _rapport())).status_code == 204
    assert len(journal) == 60
    r = await _poster(client, _rapport())
    assert r.status_code == 204
    assert len(journal) == 60                         # le 61e n'est pas journalisé


def test_la_fenetre_repart_apres_une_minute():
    t = 1000.0
    assert all(securite._autorise(t) for _ in range(60))
    assert not securite._autorise(t + 1)
    assert securite._autorise(t + 61)


@pytest.mark.asyncio
async def test_autres_methodes_non_exposees(client):
    assert (await client.get("/api/securite/csp-rapport")).status_code == 405


@pytest.mark.asyncio
async def test_chaque_rapport_d_un_lot_compte_contre_la_limite(client, journal):
    lot = [{"type": "csp-violation", "body": {"documentURL": "https://e.test/p", "effectiveDirective": "img-src",
                                              "blockedURL": f"https://c.test/{i}", "lineNumber": i}} for i in range(20)]
    for _ in range(5):
        assert (await _poster(client, lot, RJSON)).status_code == 204
    assert len(journal) == 60            # 100 rapports reçus, 60 journalisés au plus
    assert (await _poster(client, lot, RJSON)).status_code == 204
    assert len(journal) == 60


@pytest.mark.asyncio
async def test_json_imbrique_de_8_ko_donne_400_pas_500(client, journal):
    corps = b"[" * 8000
    r = await _poster(client, corps)
    assert r.status_code == 400
    assert journal == []


@pytest.mark.asyncio
async def test_limite_appliquee_avant_le_parsing(client, journal):
    securite._fenetre.update(debut=__import__("time").monotonic(), compte=60)
    r = await _poster(client, b"[" * 8000)           # saturé : 204 sans même tenter de lire le JSON
    assert r.status_code == 204 and journal == []


@pytest.mark.asyncio
@pytest.mark.parametrize("valeur,attendu", [
    ("inline", "inline"), ("eval", "eval"), ("data", "data"), ("blob", "blob"), ("self", "self"), ("", ""),
    ("data:image/svg+xml;base64,AAAA", "data"), ("blob:https://e.test/uuid", "blob"),
    ("https://cdn.exemple.test/a.png?token=SECRET#f", "https://cdn.exemple.test/a.png"),
])
async def test_blocked_uri_sans_requete_et_valeurs_speciales(client, journal, valeur, attendu):
    await _poster(client, _rapport(**{"blocked-uri": valeur}))
    assert journal[0][1]["blocked_uri"] == attendu


@pytest.mark.asyncio
async def test_caracteres_de_controle_retires_de_tous_les_champs(client, journal):
    sale = "a\r\nFAUX {\"level\":\"error\"}\x1b[31m\x00b\u2028c"
    await _poster(client, _rapport(**{"document-uri": "https://e.test/p" + sale, "violated-directive": "img-src" + sale,
                                      "blocked-uri": "https://e.test/x" + sale, "source-file": "https://e.test/j" + sale}))
    for valeur in journal[0][1].values():
        if isinstance(valeur, str):
            assert not any(c in valeur for c in "\r\n\x1b\x00\u2028"), repr(valeur)
