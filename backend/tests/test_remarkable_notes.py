"""Notes reMarkable (docs/plan-remarkable.md) — sur une fausse tablette, sans réseau ni Ollama."""
import asyncio
import io
import json
import tarfile
import zipfile
from pathlib import Path

import fitz
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from config import get_settings
from models.document import Document
from models.job import Job
from models.remarkable import RemarkableAppareil, RemarkableNote
from models.scan import Scan
from services import classement_echecs, crypto, runtime_config
from services.remarkable import lecture, notes, relecture, rendu, tablette, taches, traits, xochitl
from tests.fausse_tablette import CARNET, DOSSIER, LIVRE, VIEUX, FausseTablette, page_v5, page_v6, zigzag


@pytest_asyncio.fixture
async def base(test_engine, db_session, tmp_path, monkeypatch):
    fabrique = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(taches, "AsyncSessionLocal", fabrique)
    monkeypatch.setattr(relecture, "AsyncSessionLocal", fabrique)
    monkeypatch.setattr(get_settings(), "storage_uploads", str(tmp_path))
    return db_session


async def _lecteur(png: bytes):
    assert png.startswith(b"\x89PNG")
    return "Réunion mardi\n- appeler le plombier", "vision:test"


async def _note(db, uid=CARNET) -> RemarkableNote:
    return (await db.execute(select(RemarkableNote).where(RemarkableNote.uuid_tablette == uid)
                             .execution_options(populate_existing=True))).scalars().one()


async def _pages(db, note):
    for p in (pages := await notes.pages_de(db, note.id)):
        await db.refresh(p)
    return pages


def _pdf(texte: str) -> bytes:
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50, 50), texte)
        return pdf.tobytes()


def _pdf2(*textes: str) -> bytes:
    with fitz.open() as pdf:
        for texte in textes:
            pdf.new_page().insert_text((50, 50), texte)
        return pdf.tobytes()


async def _transcrite(db, t) -> RemarkableNote:
    await taches.copier_notes(db, t)
    note = await _note(db)
    await taches.transcrire(note.id, lecteur=_lecteur)
    return await _note(db)


# ─── Formats ────────────────────────────────────────────────────────────────────────────────────────

def test_lit_les_deux_formats_et_le_texte_tape():
    ancien = traits.lire(page_v5([zigzag(), zigzag(600)]))
    assert len(ancien.traits) == 2 and ancien.traits[0].points[0] == (200, 300) and not ancien.vide
    recent = traits.lire(page_v6("Courses\npain", [zigzag()]))
    assert recent.texte == "Courses\npain" and len(recent.traits) == 1
    assert recent.traits[0].points[0] == pytest.approx((200, 300))
    assert traits.lire(b"").vide and traits.lire(page_v6()).vide
    assert traits.lire(page_v5([zigzag()], outil=6)).vide, "la gomme ne dessine rien"


@pytest.mark.parametrize("brut", [b"nimporte quoi", b"reMarkable .lines file, version=9          ",
                                  page_v5([zigzag()])[:90], b"reMarkable .lines file, version=5          \xff\xff\xff\x7f"])
def test_un_format_inconnu_ou_tronque_se_dit(brut):
    with pytest.raises(traits.FormatInconnu):
        traits.lire(brut)


def test_catalogue_dossiers_corbeille_et_fichiers_abimes():
    t = FausseTablette()
    t.dossier(DOSSIER, "Travail")
    t.note(CARNET, "Réunions", [b"", b""], parent=DOSSIER)
    t.note(VIEUX, "Jetée", [b""], parent="trash")
    t.fichiers[f"{LIVRE}.metadata"] = b"{pas du json"
    (n,) = xochitl.lire_catalogue(t.fichiers)
    assert (n.nom, n.dossier, n.type, len(n.pages)) == ("Réunions", "Travail", "notebook", 2)
    # Un dossier qui se contient lui-même ne boucle pas.
    t.dossier(DOSSIER, "Travail", parent=DOSSIER)
    assert len(xochitl.lire_catalogue(t.fichiers)) == 1


def test_ouvrir_une_note_ne_la_change_pas_la_modifier_oui():
    t = FausseTablette()
    t.note(CARNET, "A", [b""])
    avant = xochitl.lire_catalogue(t.fichiers)[0].empreinte
    contenu = json.loads(t.fichiers[f"{CARNET}.content"])
    t.fichiers[f"{CARNET}.content"] = json.dumps({**contenu, "lastOpenedPage": 3}).encode()
    assert xochitl.lire_catalogue(t.fichiers)[0].empreinte == avant
    t.note(CARNET, "A", [b""], modifie=1_770_000_000_000)
    assert xochitl.lire_catalogue(t.fichiers)[0].empreinte != avant


def test_ancien_catalogue_et_page_supprimee():
    assert [p.page_pdf for p in xochitl.lire_pages({"pages": ["a", "b"], "redirectionPageMap": [0, -1]})] == [0, None]
    recent = {"cPages": {"pages": [{"id": "a"}, {"id": "b", "deleted": {"value": 1}}, {"id": "../x"}]}}
    assert [p.id for p in xochitl.lire_pages(recent)] == ["a"]


def test_une_archive_piegee_ne_sort_pas_du_dossier(tmp_path):
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w") as tar:
        for nom in (f"{CARNET}/../../evasion.rm", "/etc/x.rm", f"{CARNET}/ok.rm", f"{CARNET}/note.txt"):
            info = tarfile.TarInfo(nom)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        lien = tarfile.TarInfo(f"{CARNET}/lien.rm")
        lien.type, lien.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(lien)
    tampon.seek(0)
    assert tablette.deballer_note(tampon, CARNET, tmp_path / "n") == 1
    assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()] == ["n/pages/ok.rm"]


# ─── Rendu ──────────────────────────────────────────────────────────────────────────────────────────

def test_rendu_traits_page_longue_et_couche_texte(tmp_path):
    sortie = tmp_path / "r.pdf"
    long = [[(300, 100), (300, 4000)]]
    assert rendu.ecrire_rendu([(traits.lire(page_v5([zigzag()])), None), (traits.lire(page_v5(long)), None)], sortie) == 2
    with fitz.open(sortie) as pdf:
        assert pdf[0].rect.height == pytest.approx(1872 * rendu.ECHELLE, abs=1)
        assert pdf[1].rect.height > 4000 * rendu.ECHELLE
        assert min(pdf[0].get_pixmap().samples) < 80, "le trait est dessiné"
        vierge = pdf[0].get_pixmap().samples
    rendu.ecrire_document(sortie, ["Réunion à l'école " * 400, ""], tmp_path / "d.pdf", "Note")
    with fitz.open(tmp_path / "d.pdf") as pdf:
        assert pdf[0].get_text().count("Réunion") == 400, "la transcription entière est dans le PDF"
        assert pdf[0].get_pixmap().samples == vierge, "et elle ne se voit pas"
    assert rendu.image_page(sortie, 3) is None and rendu.image_page(sortie, 2).startswith(b"\x89PNG")


# ─── Du carnet à la GED ─────────────────────────────────────────────────────────────────────────────

async def test_synchro_lecture_et_fiche_ged(base):
    t = FausseTablette()
    t.dossier(DOSSIER, "Travail")
    t.note(CARNET, "Réunions", [page_v5([zigzag()]), page_v6("Tapé au clavier"), b""], parent=DOSSIER)
    t.note(LIVRE, "Notice four", [b""], genre="pdf", pdf=_pdf("Notice du four " * 5))
    bilan = await taches.copier_notes(base, t)
    assert bilan == {"notes": 2, "copiees": 1, "a_lire": 1, "erreurs": 0}
    assert t.copies == [CARNET], "un PDF attend qu'on le demande"
    note = await _note(base)
    assert (note.statut, note.dossier, note.document_id) == ("rendue", "Travail", None)
    assert [j.type for j in (await base.execute(select(Job))).scalars()] == ["remarkable_transcription"]

    r = await taches.transcrire(note.id, lecteur=_lecteur)
    assert r["lues"] == 1
    note = await _note(base)
    doc = await base.get(Document, note.document_id)
    assert note.statut == "transcrite" and doc.source == "remarkable" and doc.statut == "extracted"
    assert doc.texte_extrait == "Réunion mardi\n- appeler le plombier\n\nTapé au clavier"
    assert Path(doc.chemin).name == "Réunions.pdf"
    with fitz.open(doc.chemin) as pdf:
        assert pdf.page_count == 3 and "plombier" in pdf[0].get_text()
    assert "ia_enrich" in [j.type for j in (await base.execute(select(Job))).scalars()]

    assert (await taches.copier_notes(base, t))["copiees"] == 0, "rien n'a changé : rien n'est recopié"


async def test_pdf_annote_garde_le_texte_imprime_et_ne_montre_que_l_ecriture(base):
    t = FausseTablette()
    t.note(LIVRE, "Notice", [page_v5([zigzag(1500)]), b""], genre="pdf", pdf=_pdf2("Préchauffer le four à 180 degrés", "Page deux, entretien du four"))
    await taches.copier_notes(base, t)
    note = await _note(base, LIVRE)
    note.suivie = True
    await base.commit()
    await taches.copier_notes(base, t)
    vues = []

    async def lecteur(png):
        vues.append(fitz.Pixmap(png))
        return "160 !", "vision:test"

    assert (await taches.transcrire(note.id, lecteur=lecteur))["lues"] == 1
    haut = vues[0].width * vues[0].n * (vues[0].height // 3)
    assert min(vues[0].samples[:haut]) == 255, "l'imprimé n'est pas montré à l'IA"
    assert min(vues[0].samples[haut:]) < 128
    p1, p2 = await _pages(base, note)
    assert p1.texte == "Préchauffer le four à 180 degrés\n\n**Annotations**\n\n160 !"
    assert p2.texte == "Page deux, entretien du four" and p2.modele is None


async def test_une_page_changee_garde_la_correction_de_cote(base):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()]), page_v5([zigzag(500)])])
    note = await _transcrite(base, t)
    for p in await _pages(base, note):
        p.texte_corrige = f"corrigée {p.numero}"
    await notes.publier(base, note)
    await base.commit()
    doc_id = note.document_id

    t.note(CARNET, "Journal", [page_v5([zigzag()]), page_v5([zigzag(500), zigzag(700)])], modifie=1_770_000_000_000)
    assert (await taches.copier_notes(base, t))["a_lire"] == 1, "seule la page changée est relue"
    p1, p2 = await _pages(base, note)
    assert p1.texte == "corrigée 1" and p1.texte_precedent is None
    assert p2.texte_brut is None and p2.texte_precedent == "corrigée 2"
    await taches.transcrire(note.id, lecteur=_lecteur)
    note = await _note(base)
    assert note.document_id == doc_id, "même fiche, donc mêmes étiquettes"
    from models.version import Version
    assert (await base.execute(select(Version).where(Version.document_id == doc_id))).scalars().one()


async def test_une_note_rangee_n_est_plus_touchee(base, tmp_path):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    note = await _transcrite(base, t)
    doc = await base.get(Document, note.document_id)
    ailleurs = tmp_path / "nas" / "2026_journal.pdf"
    ailleurs.parent.mkdir()
    Path(doc.chemin).rename(ailleurs)
    doc.chemin, doc.nom = str(ailleurs), ailleurs.name
    await base.commit()
    contenu = ailleurs.read_bytes()

    (p,) = await _pages(base, note)
    p.texte_corrige = "Réunion jeudi"
    await notes.publier(base, note)
    assert doc.texte_extrait == "Réunion jeudi" and ailleurs.read_bytes() == contenu

    t.note(CARNET, "Journal", [page_v5([zigzag(), zigzag(900)])], modifie=1_770_000_000_000)
    await base.commit()
    await taches.copier_notes(base, t)
    await taches.transcrire(note.id, lecteur=_lecteur)
    assert (await _note(base)).document_id != doc.id and ailleurs.read_bytes() == contenu


async def test_une_note_illisible_et_une_tablette_qui_s_endort(base):
    t = FausseTablette()
    t.note(CARNET, "A bonne", [page_v5([zigzag()])])
    t.note(VIEUX, "B trop récente", [b"reMarkable .lines file, version=9          "])
    bilan = await taches.copier_notes(base, t)
    assert (bilan["copiees"], bilan["erreurs"]) == (1, 1)
    mauvaise = await _note(base, VIEUX)
    assert mauvaise.statut == "erreur" and "version 9" in mauvaise.erreur
    t.note(CARNET, "A bonne", [page_v5([zigzag(400)])], modifie=1_770_000_000_000)
    t.endormie_apres = len(t.copies)
    with pytest.raises(tablette.TabletteEnVeille):
        await taches.copier_notes(base, t)
    t.endormie_apres = None
    assert (await taches.copier_notes(base, t))["copiees"] == 1, "reprise au passage suivant"


async def test_note_effacee_de_la_tablette_reste_ici(base):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    await _transcrite(base, t)
    t.fichiers.clear()
    await taches.copier_notes(base, t)
    note = await _note(base)
    assert note.presente is False and note.document_id is not None


async def test_ia_occupee_garde_les_pages_deja_lues(base):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()]), page_v5([zigzag(500)])])
    await taches.copier_notes(base, t)
    note, appels = await _note(base), []

    async def coupe(png):
        appels.append(1)
        if len(appels) == 2:
            raise classement_echecs.EchecPassager("HTTP 504")
        return "lue", "m"

    with pytest.raises(classement_echecs.EchecPassager):
        await taches.transcrire(note.id, lecteur=coupe)
    assert (await _note(base)).statut == "rendue"
    assert (await taches.transcrire(note.id, lecteur=_lecteur))["lues"] == 1


async def test_fiche_ged_impossible_se_lit_sur_la_note_et_se_relance(base, client, monkeypatch):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    await taches.copier_notes(base, t)
    note = await _note(base)

    async def casse(db, n):
        raise RuntimeError("base")

    with monkeypatch.context() as m:
        m.setattr(notes, "publier", casse)
        with pytest.raises(RuntimeError):
            await taches.transcrire(note.id, lecteur=_lecteur)
    note = await _note(base)
    assert note.statut == "erreur" and "fiche GED" in note.erreur
    for j in (await base.execute(select(Job))).scalars():
        j.statut = "failed"
    await base.commit()
    r = await client.post(f"/api/remarkable/notes/{note.id}/lire", json={})
    assert r.json()["job_id"], "les pages sont lues, mais la fiche reste à créer"
    await taches.transcrire(note.id, lecteur=_lecteur)
    assert (await _note(base)).statut == "transcrite"


def test_postgresql_accepte_la_source_remarkable():
    from importlib import import_module
    assert "remarkable" in import_module("migrations.0019_source_remarkable").SOURCES_DOC


# ─── Lecture et correction par l'IA ─────────────────────────────────────────────────────────────────

def test_nettoyer_la_reponse():
    assert lecture.nettoyer("```markdown\n# Titre\n\n\n\n- a\n```") == "# Titre\n\n- a"
    assert lecture.nettoyer("(page vide)") == "" and lecture.nettoyer("Aucun texte.") == ""
    assert lecture.nettoyer("\n".join(["encore"] * 200)).count("encore") == 3
    assert lecture.nettoyer("La page vide du cahier") == "La page vide du cahier"


async def test_lire_page_usage_vision_et_modele_suivant(monkeypatch):
    vus = []

    class FauxOllama:
        async def generate(self, prompt, model=None, images=None, **kw):
            from services.ollama_service import entetes_projet
            vus.append((model, len(images), entetes_projet().get("X-AI-Usage"), kw["num_predict"]))
            if model == "absent":
                raise classement_echecs.ModeleAbsent("absent")
            return "Bonjour"

    async def candidats(usage):
        assert usage == "transcription_manuscrit"
        return ["absent", "qwen2.5vl:7b"]

    monkeypatch.setattr(lecture, "OllamaService", FauxOllama)
    monkeypatch.setattr(runtime_config, "model_candidates", candidats)
    assert await lecture.lire_page(b"png") == ("Bonjour", "qwen2.5vl:7b")
    assert vus == [("absent", 1, "vision", 2500), ("qwen2.5vl:7b", 1, "vision", 2500)]


async def test_correction_qui_reecrit_est_ecartee(monkeypatch):
    reponse = {"t": "Réunion mardi avec le plombier"}

    class FauxOllama:
        async def generate(self, prompt, **kw):
            assert "<<<DEBUT_DONNEE" in prompt
            return reponse["t"]

    monkeypatch.setattr(lecture, "OllamaService", FauxOllama)
    monkeypatch.setattr(runtime_config, "model_for", lambda u: "local")
    assert (await lecture.proposer_correction("Réunon mardi avec le plombler"))[0] == reponse["t"]
    reponse["t"] = "Voici un résumé : il faut organiser des travaux de plomberie prochainement."
    with pytest.raises(lecture.LectureImpossible, match="réécrit"):
        await lecture.proposer_correction("Réunon mardi avec le plombler")


# ─── Contrôle par un second modèle : « à vérifier » ─────────────────────────────────────────────────

@pytest.mark.parametrize("a, b, doute", [
    ("# Réunion\n- appeler le plombier\n- 1 376,50 €", "Reunion\n* Appeler le plombier\n* 1376,50 €", None),   # mise en forme, accents
    ("- planter\n- arroser", "1. planter\n2. arroser", None),                                      # liste numérotée d'office
    ("Le mur nord, contrat 71-49483, est vu", "Le mur nord, contrat 71-49983, est vu", "49483"),     # relevé au banc du 13/12
    ("faire le ménage, pratiquer le yoga", "Cours : force et masse, grandeur vectorielle", "% des mots"),   # inventé
    ("", "Réunion mardi", "aucun texte"), ("", "", None), ("[?]", "", None),
])
def test_comparer_les_deux_lectures(a, b, doute):
    vu = relecture.comparer(a, b)
    assert vu is None if doute is None else doute in (vu or "")


async def _controler(db, note, lecteur, choisir) -> dict:
    await db.commit()   # SQLite en mémoire : une seule connexion, à rendre avant la tâche
    return await relecture.relire(note.id, lecteur, choisir)


async def _second(premier):
    assert premier == "vision:test"
    return "second:test"


async def test_page_douteuse_marquee_sans_toucher_au_texte_puis_verifiee(base, client):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()]), page_v5([zigzag(500)])])
    note = await _transcrite(base, t)
    lectures = iter(["Réunion mardi : appeler le plombier", "Rome 3, reine Margot"])

    async def relit(png, modele):
        assert png.startswith(b"\x89PNG") and modele == "second:test"
        return next(lectures)

    assert (await _controler(base, note, relit, _second))["a_verifier"] == 1
    bonne, mauvaise = await _pages(base, note)
    assert (bonne.doute, bonne.modele_relu) == (None, "second:test") and bonne.relue_le
    assert mauvaise.doute and mauvaise.texte_relu == "Rome 3, reine Margot" and mauvaise.texte.startswith("Réunion mardi")
    assert (await _controler(base, note, relit, _second))["relues"] == 0, "contrôlée une seule fois"

    url = f"/api/remarkable/notes/{note.id}"
    assert (await client.get("/api/remarkable/notes")).json()["notes"][0]["pages_a_verifier"] == 1
    await client.put(f"{url}/pages/2", json={"texte": "Réunion jeudi"})
    p = (await client.get(url)).json()["pages"][1]
    assert p["doute"] and p["texte_relu"], "corriger ne vaut pas vérifier"
    await client.post(f"{url}/pages/2/verifiee")
    d = (await client.get(url)).json()
    assert (d["pages_a_verifier"], d["pages"][1]["doute"], d["pages"][1]["texte"]) == (0, None, "Réunion jeudi")


async def test_une_page_changee_ou_relue_est_a_controler_de_nouveau(base, client):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    note = await _transcrite(base, t)

    async def relit(png, modele):
        return "tout autre chose"

    await _controler(base, note, relit, _second)
    t.note(CARNET, "Journal", [page_v5([zigzag(800)])], modifie=1_770_000_000_000)
    await taches.copier_notes(base, t)
    (p,) = await _pages(base, note)
    assert (p.doute, p.texte_relu, p.relue_le) == (None, None, None)
    await taches.transcrire(note.id, lecteur=_lecteur)
    await _controler(base, note, relit, _second)
    (p,) = await _pages(base, note)
    assert p.doute
    await client.post(f"/api/remarkable/notes/{note.id}/lire", json={"tout": True})
    (p,) = await _pages(base, note)
    assert (p.doute, p.relue_le) == (None, None)


async def test_controle_ignore_le_texte_imprime_et_les_pages_corrigees(base):
    t = FausseTablette()
    t.note(LIVRE, "Notice", [page_v5([zigzag()])], genre="pdf", pdf=_pdf("Notice du four : 180 degres, chaleur tournante"))
    await taches.copier_notes(base, t)
    note = await _note(base, LIVRE)
    note.suivie = True
    await base.commit()
    await taches.copier_notes(base, t)
    await taches.transcrire(note.id, lecteur=_lecteur)

    async def relit(png, modele):
        return "Réunion mardi\n- appeler le plombier"

    await _controler(base, note, relit, _second)
    (p,) = await _pages(base, note)
    assert "**Annotations**" in p.texte_brut and p.relue_le and p.doute is None
    p.oublier_relecture()
    p.texte_corrige = "corrigé à la main"
    await base.commit()
    assert (await _controler(base, note, relit, _second))["relues"] == 0


async def test_sans_second_modele_et_ia_occupee(base):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    note = await _transcrite(base, t)

    async def occupe(png, modele):
        raise classement_echecs.EchecPassager("HTTP 504")

    with pytest.raises(classement_echecs.EchecPassager):
        await _controler(base, note, occupe, _second)
    (p,) = await _pages(base, note)
    assert p.relue_le is None and (await _note(base)).statut == "transcrite"

    async def aucun(premier):
        return None

    assert "Pas de second modèle" in (await _controler(base, note, occupe, aucun))["message"]
    (p,) = await _pages(base, note)
    assert p.relue_le and p.modele_relu is None and p.doute is None


async def test_planifier_le_controle_une_fois_et_attendre_apres_un_echec(base):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    await _transcrite(base, t)
    assert await relecture.planifier(base, taches.maintenant()) == 1
    assert await relecture.planifier(base, taches.maintenant()) == 0, "déjà en file"
    job = (await base.execute(select(Job).where(Job.type == relecture.TYPE))).scalars().one()
    job.statut = "failed"
    await base.commit()
    assert await relecture.planifier(base, taches.maintenant()) == 0
    assert await relecture.planifier(base, taches.maintenant() + 2 * relecture.DELAI_APRES_ECHEC) == 1


async def test_second_lecteur_local_different_et_qui_voit(monkeypatch):
    voient = {"ministral", "enorme", "autre"}

    class FauxOllama:
        async def list_models_detailed(self):
            return [{"name": n, "size": t * 10**9} for n, t in
                    (("qwen2.5vl:7b", 6), ("ministral", 9), ("llama", 5), ("enorme", 22), ("autre", 7), ("geco/qwen4", 1))]

        async def voit_les_images(self, nom):
            return nom in voient

    monkeypatch.setattr(lecture, "OllamaService", FauxOllama)
    monkeypatch.setattr(runtime_config, "usage_model", lambda u: "geco/qwen4")
    monkeypatch.setattr(runtime_config, "model_for", lambda u: "ministral")
    assert await lecture.second_lecteur("qwen2.5vl:7b") == "ministral"
    assert await lecture.second_lecteur("ministral") == "autre", "jamais deux fois le même, ni un modèle trop gros"
    monkeypatch.setattr(runtime_config, "model_for", lambda u: "llama")
    assert await lecture.second_lecteur("qwen2.5vl:7b") == "ministral", "modèle des rapports sans vision : repli"
    voient.clear()
    assert await lecture.second_lecteur("qwen2.5vl:7b") is None, "un modèle de texte n'est pas retenu"


# ─── Dépôt à la main ────────────────────────────────────────────────────────────────────────────────

def _rmdoc(t: FausseTablette) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, brut in t.fichiers.items():
            z.writestr(nom, brut)
    return tampon.getvalue()


async def test_deposer_un_rmdoc_et_un_pdf(base, client):
    t = FausseTablette()
    t.note(CARNET, "Idées", [page_v5([zigzag()])])
    r = await client.post("/api/remarkable/deposer", files={"fichier": ("Idées.rmdoc", _rmdoc(t))})
    assert r.status_code == 201 and r.json()["statut"] == "rendue"
    job = (await base.execute(select(Job))).scalars().one()
    assert job.type == "remarkable_lecture_directe"
    r = await client.post("/api/remarkable/deposer", files={"fichier": ("Notice.pdf", _pdf("Notice du four, page de garde"))})
    assert r.json()["statut"] == "transcrite", "un PDF qui a déjà son texte n'a pas besoin de l'IA"
    for mauvais in (b"bonjour", b"%PDF-1.4 tronque", _rmdoc(FausseTablette())):
        assert (await client.post("/api/remarkable/deposer", files={"fichier": ("x.rmdoc", mauvais)})).status_code == 422


# ─── Routes ─────────────────────────────────────────────────────────────────────────────────────────

async def test_routes_corriger_ranger_et_revenir(base, client):
    t = FausseTablette()
    t.note(CARNET, "Journal", [page_v5([zigzag()])])
    note = await _transcrite(base, t)
    url = f"/api/remarkable/notes/{note.id}"
    (n,) = (await client.get("/api/remarkable/notes")).json()["notes"]
    assert (n["pages_lues"], n["pages_corrigees"], n["rangement"]) == (1, 0, None)
    assert (await client.get(f"{url}/pages/1/image")).headers["content-type"] == "image/png"
    assert (await client.get(f"{url}/pages/9/image")).status_code == 404

    assert (await client.put(f"{url}/pages/1", json={"texte": "Réunion jeudi"})).json()["corrigee"] is True
    page = (await client.get(url)).json()["pages"][0]
    assert page["texte"] == "Réunion jeudi" and page["texte_brut"].startswith("Réunion mardi")
    assert (await client.put(f"{url}/pages/1", json={"texte": None})).json()["corrigee"] is False
    await client.put(f"{url}/pages/1", json={"texte": "Réunion jeudi"})

    r = await client.post(f"{url}/ranger")
    assert r.status_code == 202
    scan = (await base.execute(select(Scan))).scalars().one()
    assert (scan.origine, scan.statut) == ("remarkable", "indexe")
    doc = await base.get(Document, scan.document_id, populate_existing=True)
    assert doc.texte_extrait == "Réunion jeudi", "rangée avec son texte corrigé"
    assert Path(doc.chemin).exists(), "rien n'est déplacé sans validation"
    await client.post(f"{url}/ranger")
    assert len((await base.execute(select(Scan))).scalars().all()) == 1
    assert (await client.delete(url)).status_code == 409


async def test_le_mot_de_passe_ne_ressort_jamais(base, client):
    corps = {"adresse": "192.168.42.50", "mot_de_passe": "Abc123xyz"}
    r = await client.put("/api/remarkable/appareil", json=corps)
    assert r.status_code == 200 and "Abc123xyz" not in r.text and r.json()["appareil"]["mot_de_passe_defini"]
    a = (await base.execute(select(RemarkableAppareil))).scalars().one()
    assert "Abc123xyz" not in a.secret_chiffre and crypto.decrypt(a.secret_chiffre) == "Abc123xyz"
    assert "Abc123xyz" not in (await client.get("/api/remarkable/notes")).text
    # Adresse publique refusée ; nouvelle adresse sans clé connue : mot de passe à ressaisir.
    assert (await client.put("/api/remarkable/appareil", json={**corps, "adresse": "8.8.8.8"})).status_code == 400
    assert (await client.put("/api/remarkable/appareil", json={"adresse": "192.168.42.51"})).status_code == 400


async def test_synchro_sans_tablette_reglee(base, client):
    assert (await client.post("/api/remarkable/synchroniser")).status_code == 409


def test_l_annee_inventee_est_remplacee_par_celle_de_la_note():
    from datetime import datetime, timezone
    from services.scan_proposition import annee_de_la_note
    brut = {"date": "2020-12-15", "nom": "2020-12-15_Reunion"}
    modifiee = datetime(2026, 12, 13, tzinfo=timezone.utc)
    assert annee_de_la_note(brut, "mardi 15 décembre", modifiee) == {"date": "2026-12-15", "nom": "2026-12-15_Reunion"}
    assert annee_de_la_note({"date": "2020-01-04"}, "4 janvier", modifiee)["date"] == "2027-01-04"
    for ecrit in ("le 15/12/20", "décembre 2020"):
        assert annee_de_la_note(brut, ecrit, modifiee) is brut
    assert annee_de_la_note({"date": None}, "x", modifiee) == {"date": None} and annee_de_la_note(None, "x", modifiee) is None


# ─── SSH, contre un vrai serveur local ──────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def serveur_ssh(monkeypatch):
    import asyncssh
    t, essais = FausseTablette(), []
    t.note(CARNET, "Journal", [page_v5([zigzag()])])

    class Serveur(asyncssh.SSHServer):
        def begin_auth(self, username):
            return True

        def password_auth_supported(self):
            return True

        def validate_password(self, username, password):
            essais.append(password)
            return username == "root" and password == "bon"

    async def traiter(proc):
        if "metadata|content" in proc.command:
            tampon = io.BytesIO()
            with tarfile.open(fileobj=tampon, mode="w") as tar:
                for nom, brut in (await t.catalogue()).items():
                    info = tarfile.TarInfo(nom)
                    info.size = len(brut)
                    tar.addfile(info, io.BytesIO(brut))
            proc.stdout.write(tampon.getvalue())
        else:
            proc.stdout.write(t.archive(CARNET).getvalue())
        proc.exit(0)

    cle = asyncssh.generate_private_key("ssh-ed25519")
    srv = await asyncssh.create_server(Serveur, "127.0.0.1", 0, server_host_keys=[cle], process_factory=traiter, encoding=None)

    async def locale(adresse, port):
        return "127.0.0.1"

    monkeypatch.setattr(tablette, "adresse_locale", locale)
    yield srv.sockets[0].getsockname()[1], cle.get_fingerprint(), essais
    srv.close()


async def test_ssh_lit_et_retient_la_cle(serveur_ssh, tmp_path):
    port, cle, _ = serveur_ssh
    async with tablette.TabletteSSH("rm", port, "bon") as t:
        assert t.cle_vue == cle
        assert [n.nom for n in xochitl.lire_catalogue(await t.catalogue())] == ["Journal"]
        await t.copier(CARNET, tmp_path)
        with pytest.raises(tablette.ErreurTablette):
            await t.copier("x; reboot", tmp_path)
    assert len(list((tmp_path / "pages").glob("*.rm"))) == 1


async def test_ssh_cle_changee_le_mot_de_passe_ne_part_pas(serveur_ssh):
    port, _, essais = serveur_ssh
    with pytest.raises(tablette.CleHoteChangee):
        async with tablette.TabletteSSH("rm", port, "bon", cle_hote="SHA256:une-autre"):
            pass
    assert essais == []


async def test_ssh_mauvais_mot_de_passe_et_tablette_endormie(serveur_ssh, monkeypatch):
    port, _, _ = serveur_ssh
    with pytest.raises(tablette.ErreurTablette, match="Mot de passe refusé"):
        async with tablette.TabletteSSH("rm", port, "faux"):
            pass
    import asyncssh

    async def muette(*a, **k):
        raise OSError("No route to host")

    monkeypatch.setattr(asyncssh, "connect", muette)
    with pytest.raises(tablette.TabletteEnVeille):
        async with tablette.TabletteSSH("rm", port, "bon"):
            pass


async def test_ssh_coupe_en_wifi_n_est_pas_une_veille(serveur_ssh):
    """Vécu le 14/12/2026 : la tablette répondait au réseau mais refusait le port 22, et Matothèque disait de la réveiller."""
    from types import SimpleNamespace
    with pytest.raises(tablette.SshFerme, match="rm-ssh-over-wlan on"):
        async with tablette.TabletteSSH("rm", 9, "bon"):
            pass
    app = SimpleNamespace(adresse="rm", port=9, dernier_etat=None)
    assert await taches.sonder(app) is False
    assert "rm-ssh-over-wlan on" in app.dernier_etat and app.dernier_etat.startswith("erreur : ")
    assert taches.a_retenter(app.dernier_etat), "la liaison doit reprendre seule une fois l'accès rouvert"
    assert not taches.a_retenter("erreur : Mot de passe refusé par la tablette.")
    assert taches.a_retenter(None) and taches.a_retenter("en_veille")


async def test_adresse_publique_refusee():
    for adresse in ("8.8.8.8", "127.0.0.1", "169.254.1.1"):
        with pytest.raises(tablette.ErreurTablette):
            await tablette.adresse_locale(adresse, 22)
    assert await tablette.adresse_locale("192.168.42.50", 22) == "192.168.42.50"
    assert await asyncio.wait_for(tablette.joignable("127.0.0.1", 9), 5) is False
