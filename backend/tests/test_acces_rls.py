"""
Le filtre dans la base (RLS) — plan accès par dossier, étape 3 (12/12/2026, décision D4).

Sur un VRAI PostgreSQL seulement (`PG_TEST_DATABASE_URL`, base jetable : le schéma public y est recréé).
Critères d'acceptation :
  - installé puis vérifié, idempotent au second démarrage ;
  - une personne sans ouverture ne voit AUCUN document, ni ses métadonnées, versions, faits ;
  - un dossier ouvert : ses documents seulement (pas le dossier voisin au nom proche) ;
  - une catégorie ouverte : ses documents, où qu'ils soient ;
  - impossible de lire ou de modifier un document invisible ; le filtre tient d'une transaction à l'autre ;
  - administrateur / worker (aucun périmètre) : tout, comme avant.
Données fictives.
"""
import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text, update

PG_URL = os.environ.get("PG_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not PG_URL, reason="PG_TEST_DATABASE_URL non définie")

NAS = "smb://192.168.42.200"


@pytest_asyncio.fixture
async def base():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from models import Base
    from models.acces import AccesOuverture
    from models.auth import Utilisateur
    from models.document import Document
    from models.fait_document import FaitDocument
    from models.metadata import MetadonneeIA
    from models.version import Version
    from services import acces_base

    moteur = create_async_engine(PG_URL)
    async with moteur.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)
    assert await acces_base.installer(moteur) is True
    assert await acces_base.installer(moteur) is True          # second démarrage : rien à refaire
    acces_base.installer_ecouteur()

    fabrique = async_sessionmaker(moteur, class_=AsyncSession, expire_on_commit=False)
    async with fabrique() as s:
        def doc(chemin):
            return Document(nom=chemin.rsplit("/", 1)[-1], chemin=chemin, extension="pdf",
                            hash_sha256=uuid.uuid4().hex, statut="enriched", taille_octets=1)
        d = {"mlb": doc(f"{NAS}/homes/MLB/recette.pdf"), "voisin": doc(f"{NAS}/homes/MLBis/secret.pdf"),
             "tom": doc(f"{NAS}/homes/Tom/facture.pdf")}
        s.add_all(d.values())
        await s.flush()
        for cle, cat in (("mlb", "Divers"), ("voisin", "Santé"), ("tom", "Recettes")):
            s.add(MetadonneeIA(document_id=d[cle].id, categorie=cat, entites={}))
            s.add(Version(document_id=d[cle].id, numero_version=1, hash_sha256="h"))
            s.add(FaitDocument(document_id=d[cle].id, extraction="essai", empreinte_texte="t",
                               empreinte_prompt="p", faits={}))
        gens = {n: Utilisateur(emetteur="i", sub=n, role="enfant", identifiant=n, groupes=[]) for n in ("lea", "rien")}
        s.add_all(gens.values())
        await s.flush()
        s.add(AccesOuverture(utilisateur_id=gens["lea"].id, type="dossier", valeur=f"{NAS}/homes/MLB"))
        await s.commit()
    yield {"fabrique": fabrique, "docs": d, "gens": gens, "moteur": moteur}
    await moteur.dispose()


async def _comme(base, qui: str | None, fn):
    from services import acces_base
    jeton = acces_base.perimetre.set(str(base["gens"][qui].id) if qui else None)
    try:
        async with base["fabrique"]() as s:
            return await fn(s)
    finally:
        acces_base.perimetre.reset(jeton)


async def _noms(s):
    from models.document import Document
    return set((await s.execute(select(Document.nom))).scalars().all())


async def test_sans_ouverture_rien(base):
    from models.fait_document import FaitDocument
    from models.metadata import MetadonneeIA
    from models.version import Version

    async def lire(s):
        comptes = [(await s.execute(select(func.count()).select_from(t))).scalar()
                   for t in (MetadonneeIA, Version, FaitDocument)]
        brut = (await s.execute(text("SELECT count(*) FROM documents"))).scalar()
        return await _noms(s), comptes, brut
    assert await _comme(base, "rien", lire) == (set(), [0, 0, 0], 0)


async def test_dossier_ouvert_ses_documents_seulement(base):
    from models.metadata import MetadonneeIA

    async def lire(s):
        return await _noms(s), set((await s.execute(select(MetadonneeIA.categorie))).scalars().all())
    assert await _comme(base, "lea", lire) == ({"recette.pdf"}, {"Divers"})


async def test_categorie_ouverte_ou_qu_elle_soit(base):
    from models.acces import AccesOuverture
    async with base["fabrique"]() as s:
        s.add(AccesOuverture(utilisateur_id=base["gens"]["lea"].id, type="categorie", valeur="Recettes"))
        await s.commit()
    assert await _comme(base, "lea", _noms) == {"recette.pdf", "facture.pdf"}


async def test_un_document_invisible_ne_se_lit_ni_ne_se_modifie(base):
    from models.document import Document
    voisin = base["docs"]["voisin"].id

    async def tenter(s):
        lu = await s.get(Document, voisin)
        r = await s.execute(update(Document).where(Document.id == voisin).values(nom="pirate.pdf"))
        await s.commit()
        return lu, r.rowcount
    assert await _comme(base, "lea", tenter) == (None, 0)
    relu = await _comme(base, None, lambda s: s.get(Document, voisin))
    assert relu is not None and relu.nom == "secret.pdf"


async def test_le_filtre_tient_d_une_transaction_a_l_autre(base):
    async def deux_fois(s):
        premier = await _noms(s)
        await s.commit()
        second = await _noms(s)
        role = (await s.execute(text("SELECT current_user"))).scalar()
        return premier, second, role
    assert await _comme(base, "lea", deux_fois) == ({"recette.pdf"}, {"recette.pdf"}, "matotheque_lecteur")


async def test_administrateur_et_worker_voient_tout(base):
    assert await _comme(base, None, _noms) == {"recette.pdf", "secret.pdf", "facture.pdf"}


async def test_verifier_detecte_une_table_non_protegee(base):
    from services import acces_base
    async with base["moteur"].begin() as conn:
        await conn.execute(text("ALTER TABLE versions DISABLE ROW LEVEL SECURITY"))
    assert await acces_base.verifier(base["moteur"]) is False
    assert await acces_base.installer(base["moteur"]) is True        # le démarrage suivant répare


async def test_chacun_ne_voit_que_ses_ouvertures(base):
    from models.acces import AccesOuverture

    async def lire(s):
        return [o.valeur for o in (await s.execute(select(AccesOuverture))).scalars()]
    assert await _comme(base, "lea", lire) == [f"{NAS}/homes/MLB"]
    assert await _comme(base, "rien", lire) == []


async def test_une_politique_d_une_version_precedente_est_remplacee(base):
    from services import acces_base
    async with base["moteur"].begin() as conn:
        await conn.execute(text(f"DROP POLICY {acces_base.POLITIQUE} ON versions"))
        await conn.execute(text(f"CREATE POLICY {acces_base.PREFIXE_POLITIQUE}_v1 ON versions "
                                f"FOR ALL TO {acces_base.ROLE_LECTEUR} USING (true)"))
    assert await acces_base.installer(base["moteur"]) is True
    async with base["moteur"].connect() as conn:
        noms = (await conn.execute(text(
            "SELECT policyname FROM pg_policies WHERE tablename = 'versions'"))).scalars().all()
    assert noms == [acces_base.POLITIQUE]


async def test_le_total_n_utilise_pas_l_estimation_pour_une_personne(base):
    """`pg_class.reltuples` ignore la RLS : elle annoncerait la taille de TOUTE la GED."""
    from services import comptage
    async with base["moteur"].begin() as conn:
        await conn.execute(text("ANALYZE documents"))
    assert await _comme(base, "lea", comptage.estimer_documents) is None
    assert await _comme(base, None, comptage.estimer_documents) == 3


async def test_droits_accordes_aux_tables_qui_ne_les_ont_pas(base):
    """Une table à qui il manque un droit le retrouve au démarrage suivant ; les autres ne sont pas retouchées."""
    from services import acces_base
    async with base["moteur"].begin() as conn:
        await conn.execute(text(f"REVOKE DELETE ON notifications FROM {acces_base.ROLE_LECTEUR}"))
        manquants = (await conn.execute(text(acces_base._SANS_DROITS))).scalars().all()
    assert manquants == [f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE notifications TO {acces_base.ROLE_LECTEUR}"]
    assert await acces_base.installer(base["moteur"]) is True
    async with base["moteur"].connect() as conn:
        assert (await conn.execute(text(acces_base._SANS_DROITS))).scalars().all() == []
