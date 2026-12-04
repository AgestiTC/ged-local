"""Tests — plan partages NAS, étape 5 : fusion de `home` dans `homes/Tom` (même dossier du NAS indexé deux
fois). On garde la fiche de `homes/Tom`, on y reporte ce qui lui manque, on rattache ce qui pointait vers
l'ancienne, on retire l'ancienne de l'index ; la simulation ne touche à rien. Données fictives."""
import uuid

import pytest
from sqlalchemy import func, select

from models.document import Document
from models.document_link import DocumentLink
from models.embedding import Embedding
from models.fusion import FusionFiche
from models.job import Job
from models.metadata import MetadonneeIA
from models.regroupement import Regroupement
from models.source import Source, SourcePartage
from models.version import Version
from services.fusion_partages import (
    a_reporter, apparier, fusionner, nouvelle_adresse, prefixe, remplacer_ids, statut_apres,
)

NAS = "192.168.42.200"
PA, PN = prefixe(NAS, "home"), prefixe(NAS, "homes/Tom")


def _etat(**kw):
    base = {"texte": False, "ia": False, "ia_manuelle": False, "vecteurs": 0, "versions": 0, "statut": "catalogued"}
    base.update(kw)
    return base


class TestPur:
    def test_appariement_insensible_a_la_casse_avec_seules_et_collisions(self):
        a1, a2, a3, a4, a5 = (uuid.uuid4() for _ in range(5))
        n1, n2, n3 = (uuid.uuid4() for _ in range(3))
        paires, seules, collisions = apparier(
            [(a1, PA + "Docs/Facture.pdf"), (a2, PA + "seul.pdf"), (a3, PA + "x/Y.pdf"), (a4, PA + "X/y.pdf"),
             (a5, PA + "z.pdf")],
            [(n1, PN + "docs/facture.PDF"), (n2, PN + "x/y.pdf"), (n3, PN + "Z.pdf")], PA, PN)
        assert [(a[0], g[0]) for a, g in paires] == [(a1, n1), (a5, n3)]
        assert [s[0] for s in seules] == [a2]
        assert {c[0] for c in collisions} == {a3, a4}, "deux anciennes pour un même fichier : on n'y touche pas"

    def test_adresse_reecrite_garde_la_casse_du_fichier(self):
        assert nouvelle_adresse(PA + "Mes Docs/A.pdf", PA, PN) == f"smb://{NAS}/homes/Tom/Mes Docs/A.pdf"

    def test_on_ne_remplace_jamais_ce_que_la_gardee_a_deja(self):
        pleine = _etat(texte=True, ia=True, vecteurs=4, versions=1)
        assert a_reporter(pleine, _etat()) == ["texte", "ia", "vecteurs", "versions"]
        assert a_reporter(pleine, pleine) == []
        assert a_reporter(_etat(ia=True, ia_manuelle=True), _etat(ia=True)) == ["ia"], "corrigée à la main l'emporte"
        assert a_reporter(_etat(ia=True), _etat(ia=True, ia_manuelle=True)) == []

    def test_statut_seulement_a_la_hausse_et_jamais_pour_une_absente(self):
        assert statut_apres(_etat(), ["texte"]) == "extracted"
        assert statut_apres(_etat(texte=True, statut="extracted"), ["ia"]) == "enriched"
        assert statut_apres(_etat(statut="error"), ["texte", "ia"]) == "enriched"
        assert statut_apres(_etat(texte=True, ia=True, statut="enriched"), ["texte"]) is None
        assert statut_apres(_etat(statut="absent"), ["texte"]) is None
        assert statut_apres(_etat(), ["vecteurs"]) is None

    def test_listes_d_identifiants_reecrites_sans_doublon(self):
        assert remplacer_ids(["a", "b", "c"], {"a": "c"}) == ["c", "b"]
        assert remplacer_ids(["a", "b"], {"z": "y"}) is None
        assert remplacer_ids([], {"a": "b"}) is None


async def _doc(db, chemin, **kw) -> Document:
    d = Document(chemin=chemin, nom=chemin.rsplit("/", 1)[1], extension="pdf",
                 hash_sha256=kw.pop("hash_sha256", uuid.uuid4().hex * 2), **kw)
    db.add(d)
    await db.flush()
    return d


async def _scenario(db):
    """Trois paires (l'une traitée côté home, l'autre côté homes, la 3ᵉ des deux côtés), une seule, une copie."""
    src = Source(libelle="Tom", type="smb", hote=NAS, identifiant="Tom", usage="ged")
    db.add(src)
    await db.flush()
    db.add_all([SourcePartage(source_id=src.id, partage="home", suivi=True),
                SourcePartage(source_id=src.id, partage="homes", suivi=True)])
    h1 = await _doc(db, PA + "Factures/EDF.pdf", texte_extrait="facture edf", statut="enriched", annee_fiscale=2025)
    t1 = await _doc(db, PN + "factures/edf.pdf", statut="catalogued")
    h2 = await _doc(db, PA + "b.pdf", statut="catalogued")
    t2 = await _doc(db, PN + "b.pdf", texte_extrait="b", statut="enriched")
    h3 = await _doc(db, PA + "c.pdf", texte_extrait="c", statut="enriched")
    t3 = await _doc(db, PN + "c.pdf", texte_extrait="c", statut="enriched", doublon_de=h3.id)
    seule = await _doc(db, PA + "Seule.pdf", statut="catalogued")
    ailleurs = await _doc(db, f"smb://{NAS}/Scan/copie-edf.pdf", statut="extracted", doublon_de=h1.id)
    db.add_all([
        MetadonneeIA(document_id=h1.id, categorie="Énergie"),
        MetadonneeIA(document_id=t2.id, categorie="Divers"),
        MetadonneeIA(document_id=h3.id, categorie="Auto"),
        MetadonneeIA(document_id=t3.id, categorie="Auto (copie)"),
        Embedding(document_id=h1.id, chunk_index=0, chunk_text="facture"),
        Embedding(document_id=h1.id, chunk_index=1, chunk_text="edf"),
        Embedding(document_id=h3.id, chunk_index=0, chunk_text="c"),
        Version(document_id=h1.id, numero_version=1, hash_sha256="1" * 64),
        Job(type="indexation", statut="completed", document_id=h1.id),
        DocumentLink(source_document_id=h1.id, cible_document_id=t2.id, type_lien="reference"),
        Regroupement(nom="Énergie", document_ids=[str(h1.id), str(t1.id), str(t2.id)]),
    ])
    await db.commit()
    return dict(h1=h1.id, t1=t1.id, h2=h2.id, t2=t2.id, h3=h3.id, t3=t3.id, seule=seule.id,
                ailleurs=ailleurs.id, src=src.id)


@pytest.mark.asyncio
async def test_la_simulation_compte_sans_rien_toucher(db_session):
    ids = await _scenario(db_session)
    b = await fusionner(db_session, NAS, "home", "homes/Tom")
    assert (b.anciennes, b.paires, b.seules, b.collisions) == (4, 3, 1, 0)
    assert b.reports == {"texte": 1, "ia": 1, "vecteurs": 2, "versions": 1}
    assert b.vecteurs_reportes == 3 and b.copies_rattachees == 2 and b.reecrites == 1
    assert (await db_session.execute(select(func.count()).select_from(Document))).scalar() == 8
    assert (await db_session.get(Document, ids["h1"])) is not None
    assert (await db_session.execute(select(func.count()).select_from(FusionFiche))).scalar() == 0


@pytest.mark.asyncio
async def test_l_application_garde_homes_et_n_y_perd_rien(db_session):
    ids = await _scenario(db_session)
    b = await fusionner(db_session, NAS, "home", "homes/Tom", appliquer=True, lot=2)
    assert (b.retirees, b.reecrites, b.lots) == (3, 1, 2)

    docs = {d.id: d for d in (await db_session.execute(select(Document))).scalars()}
    assert set(docs) == {ids["t1"], ids["t2"], ids["t3"], ids["seule"], ids["ailleurs"]}
    assert not any("/home/" in d.chemin for d in docs.values()), "plus aucune fiche sous home"

    t1 = docs[ids["t1"]]
    assert (t1.texte_extrait, t1.statut, t1.annee_fiscale) == ("facture edf", "enriched", 2025)
    ia = (await db_session.execute(select(MetadonneeIA.document_id, MetadonneeIA.categorie))).all()
    assert sorted((str(i), c) for i, c in ia) == sorted(
        [(str(ids["t1"]), "Énergie"), (str(ids["t2"]), "Divers"), (str(ids["t3"]), "Auto (copie)")])
    vect = (await db_session.execute(select(Embedding.document_id, func.count()).group_by(Embedding.document_id))).all()
    assert {i: n for i, n in vect} == {ids["t1"]: 2, ids["t3"]: 1}, "aucun vecteur perdu"
    assert (await db_session.execute(select(Version.document_id))).scalars().all() == [ids["t1"]]
    assert (await db_session.execute(select(Job.document_id))).scalars().all() == [ids["t1"]]

    # Copies : t3 était la copie de h3 → elle devient l'originale ; la copie du Scan suit t1.
    assert docs[ids["t3"]].doublon_de is None
    assert docs[ids["ailleurs"]].doublon_de == ids["t1"]
    lien = (await db_session.execute(select(DocumentLink))).scalar_one()
    assert (lien.source_document_id, lien.cible_document_id) == (ids["t1"], ids["t2"])
    grp = (await db_session.execute(select(Regroupement))).scalar_one()
    assert grp.document_ids == [str(ids["t1"]), str(ids["t2"])]

    assert docs[ids["seule"]].chemin == PN + "Seule.pdf"
    journal = (await db_session.execute(select(FusionFiche))).scalars().all()
    assert len(journal) == 4
    assert {tuple(j.reporte) for j in journal if j.ancien_id == ids["h1"]} == {("texte", "ia", "vecteurs", "versions")}
    suivi = {p: s for p, s in (await db_session.execute(select(SourcePartage.partage, SourcePartage.suivi))).all()}
    assert suivi == {"home": False, "homes": True}


@pytest.mark.asyncio
async def test_interrompue_elle_reprend_la_ou_elle_en_etait(db_session):
    ids = await _scenario(db_session)
    essai = await fusionner(db_session, NAS, "home", "homes/Tom", appliquer=True, lot=1, limite=1)
    assert (essai.retirees, essai.reecrites) == (1, 0)
    assert (await db_session.get(Document, ids["seule"])).chemin.startswith(PA), "pas de réécriture pendant un essai"
    suivi = (await db_session.execute(select(SourcePartage.suivi).where(SourcePartage.partage == "home"))).scalar()
    assert suivi is True, "home reste suivi tant que la fusion n'est pas complète"

    reste = await fusionner(db_session, NAS, "home", "homes/Tom")
    assert (reste.paires, reste.seules) == (2, 1)
    fin = await fusionner(db_session, NAS, "home", "homes/Tom", appliquer=True)
    assert (fin.retirees, fin.reecrites) == (2, 1)
    assert (await fusionner(db_session, NAS, "home", "homes/Tom")).anciennes == 0


@pytest.mark.asyncio
async def test_l_outil_refuse_d_appliquer_sans_le_bon_nombre_attendu(db_session):
    from outils.fusion_partages import executer
    await _scenario(db_session)
    with pytest.raises(SystemExit):
        await executer(["--hote", NAS, "--appliquer"], db_session)
    with pytest.raises(SystemExit, match="3 paires trouvées, 5 attendues"):
        await executer(["--hote", NAS, "--appliquer", "--attendu", "5"], db_session)
    assert (await db_session.execute(select(func.count()).select_from(Document))).scalar() == 8
    sortie = await executer(["--hote", NAS, "--appliquer", "--attendu", "3"], db_session)
    assert '"retirees": 3' in sortie


@pytest.mark.asyncio
async def test_une_copie_dont_l_original_a_quitte_l_index_prend_sa_place(db_session):
    """Constaté le 04/12 après la purge des 193 absentes : 3 copies pointaient vers des fiches retirées."""
    from datetime import datetime, timezone

    from services.desindexation import promouvoir_copies_orphelines
    parti, reste = uuid.uuid4(), await _doc(db_session, PN + "orig.pdf")
    vieille = await _doc(db_session, PN + "a.zip", doublon_de=parti, date_import=datetime(2025, 1, 1, tzinfo=timezone.utc))
    jeune = await _doc(db_session, PN + "b.zip", doublon_de=parti, date_import=datetime(2026, 1, 1, tzinfo=timezone.utc))
    saine = await _doc(db_session, PN + "c.zip", doublon_de=reste.id)
    await db_session.commit()
    await promouvoir_copies_orphelines(db_session)
    await db_session.commit()
    rows = dict((await db_session.execute(select(Document.id, Document.doublon_de))).all())
    assert rows[vieille.id] is None and rows[jeune.id] == vieille.id and rows[saine.id] == reste.id
    await promouvoir_copies_orphelines(db_session)
    assert dict((await db_session.execute(select(Document.id, Document.doublon_de))).all()) == rows, "idempotent"
