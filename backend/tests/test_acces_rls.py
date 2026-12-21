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
    from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot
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
            s.add(DocumentInfos(document_id=d[cle].id, lieu_valeur="Quiberon", lieu_source="main", lieu_etat="posee"))
        lot = DocumentInfosLot(portee="homes", nb=3)      # créé par l'administrateur : sans propriétaire
        s.add(lot)
        await s.flush()
        for doc_ in d.values():
            s.add(DocumentInfosChangement(lot_id=lot.id, document_id=doc_.id, champ="lieu", avant=None, apres={"lieu": "Quiberon"}))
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


async def test_date_lieu_evenement_suivent_le_document(base):
    """Le lieu d'une photo ne se lit pas si la photo est fermée ; un lot de l'administrateur, jamais."""
    from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot

    async def lire(s):
        return [(await s.execute(select(func.count()).select_from(t))).scalar()
                for t in (DocumentInfos, DocumentInfosChangement, DocumentInfosLot)]
    assert await _comme(base, "rien", lire) == [0, 0, 0]
    assert await _comme(base, "lea", lire) == [1, 1, 0]
    assert await _comme(base, None, lire) == [3, 3, 1]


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


# ─── Étapes 4 et 5 : tâches de fond, productions, ce qui vient de la personne ───────────────────────

async def test_chacun_ses_productions_l_administrateur_tout(base):
    """`proprietaire_id` se remplit seul ; un autre ne voit rien, l'administrateur tout."""
    from models.corbeille import Corbeille
    from models.job import Job
    from models.presentation import Presentation
    from models.projet import Projet, ProjetResultat
    from models.rag_question import RagQuestion
    from models.rag_retour import RagRetour
    from models.rapport import Rapport
    from models.regroupement import Regroupement
    modeles = (Job, Rapport, Presentation, Regroupement, Projet, Corbeille, RagQuestion, ProjetResultat, RagRetour)

    async def produire(s):
        p = Projet(titre="P", mode="rapport", etat={})
        q = RagQuestion(origine="chat", question="?", sources=[], prompts=[], reglages={})
        s.add_all([Job(type="rapport", parametres={}, resultat={}), Rapport(titre="R", contenu="c", sources=[]),
                   Presentation(titre="D", slides=[], document_ids=[]), Regroupement(nom="G", document_ids=[]), p, q,
                   Corbeille(nom="x", chemin_origine="a", chemin_corbeille="b")])
        await s.flush()
        s.add_all([ProjetResultat(projet_id=p.id, type="rapport", ref="1"), RagRetour(question_id=q.id, sources={})])
        await s.commit()

    async def compter(s):
        return [(await s.execute(select(func.count()).select_from(m))).scalar() for m in modeles]
    await _comme(base, "lea", produire)
    await _comme(base, None, produire)
    assert await _comme(base, "lea", compter) == [1] * len(modeles)
    assert await _comme(base, "rien", compter) == [0] * len(modeles)
    assert await _comme(base, None, compter) == [2] * len(modeles)


async def test_ses_scans_et_ses_pieces_jointes_se_voient(base):
    from models.mail import MailCompte, MailPiece
    from models.scan import Scan
    async with base["fabrique"]() as s:
        rien = base["gens"]["rien"].id
        c = MailCompte(utilisateur_id=rien, fournisseur="autre", libelle="b", adresse="a@b.test", imap_hote="h",
                       identifiant="a")
        s.add_all([c, Scan(utilisateur_id=rien, document_id=base["docs"]["voisin"].id, statut="indexe"),
                   Scan(utilisateur_id=None, document_id=base["docs"]["mlb"].id, statut="indexe")])
        await s.flush()
        s.add(MailPiece(compte_id=c.id, partie="2", nom="f.pdf", statut="range", document_id=base["docs"]["tom"].id))
        await s.commit()

    async def nb_scans(s):
        return (await s.execute(select(func.count()).select_from(Scan))).scalar()
    assert await _comme(base, "rien", _noms) == {"secret.pdf", "facture.pdf"}
    assert await _comme(base, "rien", nb_scans) == 1, "le scan arrivé seul reste à l'administrateur"
    assert await _comme(base, "lea", _noms) == {"recette.pdf"}


async def test_deposer_ouvre_a_l_auteur_avant_l_insert(base):
    from models.document import Document
    from services import acces_base

    async def deposer(s):
        d = Document(id=uuid.uuid4(), nom="contrat.md", chemin="matotheque://contrats/1.md", extension="md",
                     hash_sha256="z", statut="extracted", taille_octets=1)
        await acces_base.ouvrir_a_l_auteur(s, d.id)
        await acces_base.ouvrir_a_l_auteur(s, d.id)          # deux fois = une ouverture
        s.add(d)
        await s.commit()
    await _comme(base, "rien", deposer)
    assert await _comme(base, "rien", _noms) == {"contrat.md"}
    assert await _comme(base, "lea", _noms) == {"recette.pdf"}


async def test_session_selon_change_de_regard_sans_toucher_la_session(base):
    from services import acces_base
    lea = str(base["gens"]["lea"].id)

    async def depuis_lea(s):
        avant = await _noms(s)
        async with acces_base.session_selon(s, None) as tout:
            entier = await _noms(tout)
        return avant, entier, await _noms(s)
    tous = {"recette.pdf", "secret.pdf", "facture.pdf"}
    assert await _comme(base, "lea", depuis_lea) == ({"recette.pdf"}, tous, {"recette.pdf"})
    async with base["fabrique"]() as s:                         # l'inverse : le worker regarde comme Léa
        assert await acces_base.perimetre_de(s, base["gens"]["lea"].id) == lea
        async with acces_base.session_selon(s, lea) as vue:
            assert await _noms(vue) == {"recette.pdf"}
        assert await _noms(s) == tous


async def test_une_tache_tourne_avec_les_droits_de_qui_l_a_lancee(base, monkeypatch):
    """Le worker (superutilisateur) exécute la tâche d'une personne sous le filtre ; une tâche de
    l'application (extraction…) tourne sans filtre mais garde son propriétaire."""
    from models.job import Job
    from services import acces_base, job_worker
    vus = {}

    async def handler(ctx):
        async with base["fabrique"]() as s:
            vus[ctx.type] = await _noms(s)
            s.add(Job(type="suite", parametres={}))             # une tâche enchaînée garde le propriétaire
            await s.commit()
        return {}
    monkeypatch.setattr(job_worker, "AsyncSessionLocal", base["fabrique"])
    monkeypatch.setattr("services.audit.emit", lambda *a, **k: _rien())
    monkeypatch.setattr("services.runtime_config.load", lambda *a, **k: _rien())
    monkeypatch.setattr(acces_base, "filtre_disponible", lambda: _vrai())
    monkeypatch.setitem(job_worker._HANDLERS, "rapport", handler)
    monkeypatch.setitem(job_worker._HANDLERS, "extraction", handler)
    lea = base["gens"]["lea"].id
    async with base["fabrique"]() as s:
        jobs = [Job(type=t, statut="running", parametres={}, proprietaire_id=lea) for t in ("rapport", "extraction")]
        s.add_all(jobs)
        await s.commit()
    for j in jobs:
        await job_worker._run(str(j.id))
    assert vus == {"rapport": {"recette.pdf"}, "extraction": {"recette.pdf", "secret.pdf", "facture.pdf"}}
    async with base["fabrique"]() as s:
        suites = (await s.execute(select(Job.proprietaire_id).where(Job.type == "suite"))).scalars().all()
        statuts = set((await s.execute(select(Job.statut).where(Job.type != "suite"))).scalars())
    assert suites == [lea, lea] and statuts == {"completed"}
    assert acces_base.perimetre.get() is None and acces_base.proprietaire.get() is None


async def _rien():
    return None


async def _vrai():
    return True


async def test_une_reunion_plaud_ne_s_ouvre_jamais_par_sa_categorie(base):
    """Décision C4 du plan PLAUD : nommément seulement."""
    from models.acces import AccesOuverture
    from models.document import Document
    from models.metadata import MetadonneeIA
    lea = base["gens"]["lea"].id
    async with base["fabrique"]() as s:
        d = Document(nom="reunion.pdf", chemin="/app/storage/uploads/plaud/x/reunion.pdf", extension="pdf",
                     hash_sha256="r", statut="enriched", source="plaud")
        s.add(d)
        await s.flush()
        s.add(MetadonneeIA(document_id=d.id, categorie="Recettes", entites={}))
        s.add(AccesOuverture(utilisateur_id=lea, type="categorie", valeur="Recettes"))
        await s.commit()
    assert await _comme(base, "lea", _noms) == {"recette.pdf", "facture.pdf"}
    async with base["fabrique"]() as s:
        s.add(AccesOuverture(utilisateur_id=lea, type="document", valeur=str(d.id)))
        await s.commit()
    assert "reunion.pdf" in await _comme(base, "lea", _noms)
