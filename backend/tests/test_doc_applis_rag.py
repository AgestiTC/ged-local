"""Tests — plan doc-applis, étape 3 (D4 revue, validée le 03/12/2026) : les `.md` d'applis PUBLIÉS dans le
wiki sont écartés des questions IA (le wiki répond déjà) ; la GED les garde, et un PDF ou un `.md` pas encore
publié reste interrogeable. Données fictives."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.document import Document
from models.publication import Publication
from models.regle_classement import RegleClassement
from services.doc_applications import ids_publies_dans_wiki
from services.search_service import recherche_hybride

PREFIXE = "smb://192.168.42.200/Partage-Nas-Mato/[GED]/Docs-applications"


async def _doc(db, chemin: str) -> Document:
    nom = chemin.rsplit("/", 1)[1]
    d = Document(chemin=chemin, nom=nom, extension=nom.rsplit(".", 1)[1], hash_sha256=nom.ljust(64, "0")[:64])
    db.add(d)
    await db.flush()
    return d


@pytest.mark.asyncio
async def test_seuls_les_md_publies_sont_ecartes(db_session):
    assert await ids_publies_dans_wiki(db_session) == set(), "rien de publié : rien d'écarté"
    db_session.add(RegleClassement(libelle="Docs des applications", prefixe_chemin=PREFIXE,
                                   tag_depuis_sous_dossier=True, actif=True))
    guide = await _doc(db_session, f"{PREFIXE}/composeur-yealink/Guide-Composeur.md")
    fiche = await _doc(db_session, f"{PREFIXE}/composeur-yealink/fiche.pdf")
    attente = await _doc(db_session, f"{PREFIXE}/autre-appli/notes.md")
    ailleurs = await _doc(db_session, "smb://192.168.42.200/Partage-Nas-Mato/Perso/Guide-Composeur.md")
    for projet, cle in (("composeur-yealink", "depot:guide-composeur"), ("gestion-projet-appli", "README")):
        db_session.add(Publication(projet=projet, cle=cle, livre="L", contenu_hash="h"))
    await db_session.flush()

    ids = await ids_publies_dans_wiki(db_session)
    assert ids == {guide.id}
    assert not ({fiche.id, attente.id, ailleurs.id} & ids), "PDF, .md en attente, homonyme hors zone : gardés"


@pytest.mark.asyncio
async def test_recherche_hybride_ecarte_seulement_si_demande():
    a, b = SimpleNamespace(id="a"), SimpleNamespace(id="b")
    trouves = [(a, None, 0.9), (b, None, 0.8)]
    with patch("services.search_service._recherche_fulltext", AsyncMock(return_value=trouves)):
        h = await recherche_hybride("composeur", None, type="text", mesurer_cosinus=False)
        assert [d.id for d, _m, _s in h.candidats] == ["a", "b"], "la GED, sans exclusion, voit tout"
        h = await recherche_hybride("composeur", None, type="text", mesurer_cosinus=False, exclure={"a"})
        assert [d.id for d, _m, _s in h.candidats] == ["b"]
        assert "a" not in h.ids_texte
