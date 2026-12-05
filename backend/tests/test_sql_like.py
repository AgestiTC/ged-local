"""Plan cohérence-structure, étape 15 — helper unique des LIKE de chemin."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from models.document import Document


def test_motif_like_echappe_les_jokers():
    from utils.sql_like import motif_like
    assert motif_like("/a/01_bebe/") == "/a/01\\_bebe/%"
    assert motif_like("/a/100%/") == "/a/100\\%/%"
    assert motif_like("C:\\x") == "C:\\\\x%"


def test_motif_like_prefixe_vide_ou_none():
    from utils.sql_like import motif_like
    assert motif_like("") == "%"
    assert motif_like(None) == "%"


def test_commence_par_emet_un_like_avec_escape():
    from utils.sql_like import commence_par
    sql = str(sa.select(Document.id).where(commence_par(Document.chemin, "/a_b/")).compile(
        dialect=postgresql.dialect()))
    assert "LIKE" in sql and "ESCAPE" in sql
    assert "ilike" not in sql.lower()


async def test_un_underscore_ne_touche_pas_le_dossier_voisin(db_session):
    from utils.sql_like import commence_par
    for chemin in ("/d/01_bebe/a.pdf", "/d/01Xbebe/b.pdf", "/d/100%/c.pdf", "/d/1000/d.pdf"):
        db_session.add(Document(chemin=chemin, nom=chemin[-5:], extension="pdf", hash_sha256="h" * 64))
    await db_session.flush()
    r = (await db_session.execute(sa.select(Document.chemin).where(
        commence_par(Document.chemin, "/d/01_bebe/")))).scalars().all()
    assert r == ["/d/01_bebe/a.pdf"]
    r = (await db_session.execute(sa.select(Document.chemin).where(
        commence_par(Document.chemin, "/d/100%/")))).scalars().all()
    assert r == ["/d/100%/c.pdf"]


def test_plus_de_motif_local_dans_les_modules():
    """Les anciennes copies locales du motif ont disparu : une seule définition."""
    import pathlib
    racine = pathlib.Path(__file__).resolve().parent.parent
    for rel in ("routers/documents.py", "routers/doc_applications.py", "services/sync_service.py",
                "services/fusion_partages.py", "services/sources_partages.py"):
        src = (racine / rel).read_text(encoding="utf-8")
        assert 'replace("%", "\\\\%")' not in src, rel
