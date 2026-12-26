"""Écran « Nouveautés » : découpage du CHANGELOG et route /api/system/nouveautes."""
import pytest

from services import nouveautes

EXEMPLE = """# Changelog — Matothèque

Toutes les modifications notables…

---

## [Unreleased]

- rien encore

## [v1.2.0] — 2026-12-26 — Le titre de la deux

### Ajouté
- **Un écran** neuf.

---

## [v1.1.0] — 2026-12-20

- Un correctif.

---

## Roadmap versions

- v2 : plus tard
"""


def test_decouper_ignore_entete_unreleased_et_roadmap():
    versions = nouveautes.decouper(EXEMPLE)
    assert [v.version for v in versions] == ["1.2.0", "1.1.0"]
    deux, une = versions
    assert (deux.date, deux.titre) == ("2026-12-26", "Le titre de la deux")
    assert deux.contenu == "### Ajouté\n- **Un écran** neuf."
    assert (une.date, une.titre) == ("2026-12-20", None)
    assert une.contenu == "- Un correctif."      # sans le séparateur « --- »
    assert "plus tard" not in une.contenu


def test_page_et_bornes(tmp_path, monkeypatch):
    fichier = tmp_path / "CHANGELOG.md"
    fichier.write_text(EXEMPLE, encoding="utf-8")
    monkeypatch.setattr(nouveautes, "EMPLACEMENTS", (tmp_path / "absent.md", fichier))
    assert nouveautes.page(0, 1) == {"total": 2, "versions": [
        {"version": "1.2.0", "date": "2026-12-26", "titre": "Le titre de la deux",
         "contenu": "### Ajouté\n- **Un écran** neuf."}]}
    assert [v["version"] for v in nouveautes.page(1, 10)["versions"]] == ["1.1.0"]
    assert nouveautes.page(-5, 0)["versions"][0]["version"] == "1.2.0"   # bornes ramenées


def test_fichier_vide_ou_absent(tmp_path, monkeypatch):
    vide = tmp_path / "CHANGELOG.md"
    vide.write_text("", encoding="utf-8")     # image construite sans le contexte « changelog »
    monkeypatch.setattr(nouveautes, "EMPLACEMENTS", (vide, tmp_path / "absent.md"))
    assert nouveautes.page() == {"total": 0, "versions": []}


def test_le_vrai_changelog_se_decoupe():
    """Le CHANGELOG du dépôt : des centaines de versions, la plus récente en tête, toutes datées."""
    versions = nouveautes.charger()
    assert len(versions) > 300
    assert all(v.date for v in versions)
    numeros = [tuple(int(x) for x in v.version.split(".")) for v in versions[:20]]
    assert numeros == sorted(numeros, reverse=True)


@pytest.mark.asyncio
async def test_route(client):
    r = await client.get("/api/system/nouveautes", params={"depart": 0, "limite": 3})
    assert r.status_code == 200
    corps = r.json()
    assert corps["total"] > 300 and len(corps["versions"]) == 3
    assert set(corps["versions"][0]) == {"version", "date", "titre", "contenu"}


def test_ouverte_aux_utilisateurs():
    from services import acces
    assert acces.classer("GET", "/api/system/nouveautes") == acces.UTILISATEUR
    assert acces.classer("GET", "/api/system/config") == acces.ADMIN
