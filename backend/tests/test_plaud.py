"""Connecteur PLAUD (docs/plan-connecteur-plaud.md) — contre un faux OpenPlaud. Données fictives, aucun réseau."""
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import fitz
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from config import get_settings
from models.auth import Utilisateur
from models.dav import DavCompte
from models.document import Document
from models.job import Job
from models.metadata import MetadonneeIA
from models.plaud import PlaudAction, PlaudConnecteur, PlaudEnregistrement
from models.taches import Tache, TacheListe
from models.version import Version
from routers import plaud as plaud_routes
from services import (
    acces, acces_ouvertures, audit, categories, classement_echecs, crypto, modeles_externes, runtime_config,
    transcription_service,
)
from services.dav import carnet
from services.plaud import client as openplaud
from services.plaud import documents, taches
from tests.test_taches import LISTE
from tests.test_taches import Faux as FauxDav

URL = "http://192.168.42.130:3002"
CLE = "op_cle_fictive_123"
UTC = timezone.utc
SON = bytes(range(256)) * 40


class FauxOpenPlaud:
    """L'API v1 de l'image riffado 0.6.4, en petit."""

    def __init__(self):
        self.fiches: dict[str, dict] = {}
        self.demandes: list[httpx.Request] = []
        self.par_page = 100
        self.eteint = False
        self.refus_429 = 0

    def poser(self, ident, titre="Point chantier", texte="Bonjour à tous. On commande la chaudière.", source="riffado",
              resume=True, actions=("Commander la chaudière", "Appeler le maçon"), **plus):
        transcript = {"source": source, "language": "fr", "text": texte, "provider": "x", "model": "y"} if texte else None
        self.fiches[ident] = {
            "id": ident, "title": titre, "created_at": "2026-12-01T09:00:00.000Z", "updated_at": f"maj-{uuid.uuid4()}",
            "recorded_at": "2026-12-01T23:30:00.000Z", "duration_ms": 754_000, "filesize_bytes": len(SON),
            "device": {"serial_number": "SN-FICTIF", "name": "Boîtier fictif", "model": "NotePro"},
            "has_transcription": transcript is not None, "has_summary": resume, "links": {},
            "transcript": transcript, "transcripts": [transcript] if transcript else [],
            "summary": {"text": "La chaudière est choisie.", "action_items": list(actions),
                        "key_points": ["Budget validé"]} if resume else None, **plus}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.demandes.append(req)
        if self.eteint:
            raise httpx.ConnectError("refusé", request=req)
        if req.headers.get("Authorization") != f"Bearer {CLE}":
            return httpx.Response(401, json={"error": "unauthorized"})
        if self.refus_429:
            self.refus_429 -= 1
            return httpx.Response(429, headers={"Retry-After": "7"})
        morceaux = req.url.path.removeprefix("/api/v1/recordings").strip("/").split("/")
        if morceaux == [""]:
            tout, debut = list(self.fiches.values()), int(req.url.params.get("cursor") or 0)
            fin = debut + self.par_page
            longs = ("transcript", "transcripts", "summary")
            return httpx.Response(200, json={
                "data": [{k: v for k, v in f.items() if k not in longs} for f in tout[debut:fin]],
                "next_cursor": str(fin) if fin < len(tout) else None, "has_more": fin < len(tout)})
        if morceaux[0] not in self.fiches:
            return httpx.Response(404, json={"error": "not_found"})
        if morceaux[1:] == ["audio"]:
            portion = req.headers.get("Range")
            if portion:
                a, b = portion.removeprefix("bytes=").split("-")
                a, b = int(a), int(b or len(SON) - 1)
                return httpx.Response(206, stream=httpx.ByteStream(SON[a:b + 1]), headers={
                    "Content-Length": str(b + 1 - a), "Content-Type": "audio/mpeg", "Content-Range": f"bytes {a}-{b}/{len(SON)}", "Accept-Ranges": "bytes"})
            return httpx.Response(200, stream=httpx.ByteStream(SON), headers={
                "Content-Length": str(len(SON)), "Content-Type": "audio/mpeg", "Accept-Ranges": "bytes"})
        return httpx.Response(200, json=self.fiches[morceaux[0]])


@pytest.fixture
def faux(monkeypatch):
    f = FauxOpenPlaud()
    monkeypatch.setattr(openplaud, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest_asyncio.fixture
async def base(test_engine, db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(taches, "AsyncSessionLocal",
                        async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False))
    monkeypatch.setattr(get_settings(), "storage_uploads", str(tmp_path / "envois"))
    db_session.add(PlaudConnecteur(url=URL, cle_chiffree=crypto.encrypt(CLE)))
    await db_session.commit()
    return db_session


async def _synchro(db) -> dict:
    async with openplaud.ClientPlaud(URL, CLE) as p:
        return await taches.synchroniser(db, p)


async def _tous(db, modele) -> list:
    return list((await db.execute(select(modele).execution_options(populate_existing=True))).scalars())


async def _un(db, ident="r1") -> PlaudEnregistrement:
    return (await db.execute(select(PlaudEnregistrement).where(PlaudEnregistrement.identifiant == ident)
                             .execution_options(populate_existing=True))).scalar_one()


class _Ctx:
    parametres: dict = {}

    async def report(self, *a, **k):
        return None


# ─── Le client ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url", ["", "ftp://192.168.1.2", "http://u:p@192.168.1.2", "http://192.168.1.2/api",
                                 "http://192.168.1.2?x=1"])
def test_adresse_illisible(url):
    with pytest.raises(openplaud.ErreurPlaud):
        openplaud.lire_url(url)


async def test_adresse_publique_refusee_et_la_cle_ne_part_pas(faux):
    with pytest.raises(openplaud.ErreurPlaud, match="réseau local"):
        async with openplaud.ClientPlaud("http://93.184.216.34:3002", CLE):
            pass
    assert faux.demandes == []


async def test_pages_suivies_jusqu_au_bout(faux):
    faux.par_page = 2
    for i in range(5):
        faux.poser(f"r{i}")
    async with openplaud.ClientPlaud(URL, CLE) as p:
        assert len(await p.lister()) == 5
    assert len(faux.demandes) == 3


async def test_429_attend_ce_que_demande_la_source(faux, monkeypatch):
    attentes = []

    async def dormir(s):
        attentes.append(s)
    monkeypatch.setattr(openplaud.asyncio, "sleep", dormir)
    faux.poser("r1")
    faux.refus_429 = 1
    async with openplaud.ClientPlaud(URL, CLE) as p:
        assert len(await p.lister()) == 1
        faux.refus_429 = 9
        with pytest.raises(openplaud.ErreurPlaud, match="patienter"):
            await p.lister()
    assert attentes[0] == 7


async def test_cle_refusee_et_source_eteinte(faux):
    async with openplaud.ClientPlaud(URL, "op_fausse") as p:
        with pytest.raises(openplaud.CleRefusee) as e:
            await p.lister()
    assert "op_fausse" not in str(e.value)
    faux.eteint = True
    async with openplaud.ClientPlaud(URL, CLE) as p:
        with pytest.raises(openplaud.PlaudInjoignable):
            await p.lister()


async def test_redirection_et_reponse_inattendue_refusees(monkeypatch):
    for rep in (httpx.Response(302, headers={"Location": "http://93.184.216.34/"}), httpx.Response(200, text="<html>"),
                httpx.Response(200, json={"data": [{"id": "../../etc"}]}), httpx.Response(200, json={"items": []})):
        monkeypatch.setattr(openplaud, "TRANSPORT", httpx.MockTransport(lambda req, rep=rep: rep))
        async with openplaud.ClientPlaud(URL, CLE) as p:
            with pytest.raises(openplaud.ErreurPlaud):
                await p.lister()


# ─── Synchronisation et document ────────────────────────────────────────────────────────────────────

async def test_un_enregistrement_un_document(base, faux):
    faux.poser("r1")
    assert await _synchro(base) == {"enregistrements": 1, "lus": 1, "erreurs": 0}
    (doc,) = await _tous(base, Document)
    # 23 h 30 UTC le 1er décembre = 0 h 30 le 2 à Paris.
    assert doc.nom == "2026-12-02 Point chantier.pdf" and doc.source == "plaud" and doc.statut == "extracted"
    for attendu in ("La chaudière est choisie.", "- Budget validé", "- Appeler le maçon", "Bonjour à tous.", "12 min"):
        assert attendu in doc.texte_extrait
    with fitz.open(doc.chemin) as pdf:
        assert "Bonjour à tous" in "".join(p.get_text() for p in pdf)
    assert "ia_enrich" in {j.type for j in await _tous(base, Job)}
    # Rejouer : rien ne bouge, aucune fiche relue.
    assert (await _synchro(base))["lus"] == 0
    assert len(await _tous(base, Document)) == 1 and await _tous(base, Version) == []
    e = await _un(base)
    assert e.statut == "transcrit" and e.origine_texte == "openplaud" and e.document_id == doc.id


async def test_changement_a_la_source_une_version_pas_un_doublon(base, faux):
    faux.poser("r1")
    await _synchro(base)
    faux.poser("r1", titre="Point chantier final", texte="Finalement on garde la chaudière.")
    assert (await _synchro(base))["lus"] == 1
    (doc,) = await _tous(base, Document)
    assert doc.nom == "2026-12-02 Point chantier final.pdf" and "on garde la chaudière" in doc.texte_extrait
    assert len(await _tous(base, Version)) == 1


async def test_supprime_de_la_ged_ne_revient_que_sur_demande(base, faux, client):
    faux.poser("r1")
    await _synchro(base)
    e = await _un(base)
    (doc,) = await _tous(base, Document)
    e.document_id = None
    await base.flush()
    await base.delete(doc)
    await base.commit()
    faux.poser("r1", texte="Un autre texte.")
    await _synchro(base)
    assert await _tous(base, Document) == []
    r = await client.post(f"/api/plaud/enregistrements/{e.id}/publier")
    assert r.status_code == 200 and r.json()["document_id"]
    assert len(await _tous(base, Document)) == 1


async def test_supprime_a_la_source_reste_ici_et_une_liste_coupee_ne_supprime_rien(base, faux):
    faux.poser("r1")
    faux.poser("r2", titre="Autre")
    await _synchro(base)
    faux.eteint = True
    with pytest.raises(openplaud.PlaudInjoignable):
        await _synchro(base)
    await base.rollback()
    assert all(e.presente for e in await _tous(base, PlaudEnregistrement))
    faux.eteint = False
    del faux.fiches["r1"]
    await _synchro(base)
    assert (await _un(base)).presente is False and len(await _tous(base, Document)) == 2


async def test_une_fiche_illisible_ne_fait_pas_perdre_les_autres(base, faux, monkeypatch):
    faux.poser("r1", titre="Mauvaise")
    faux.poser("r2", titre="Bonne")
    vrai = documents.ecrire_pdf

    def casse(texte, titre, sortie):
        if titre == "Mauvaise":
            raise ValueError("cassé")
        vrai(texte, titre, sortie)
    monkeypatch.setattr(documents, "ecrire_pdf", casse)
    assert await _synchro(base) == {"enregistrements": 2, "lus": 1, "erreurs": 1}
    assert (await _un(base)).statut == "erreur" and (await _un(base, "r2")).statut == "transcrit"
    monkeypatch.setattr(documents, "ecrire_pdf", vrai)
    assert (await _synchro(base))["lus"] == 1      # relue à la synchronisation suivante
    assert (await _un(base)).erreur is None


def test_transcription_openplaud_avant_celle_de_plaud():
    d = {"transcripts": [{"source": "plaud", "text": "du cloud"}, {"source": "riffado", "text": "du réseau", "language": "fr"}]}
    assert taches.choisir_transcription(d) == ("du réseau", "openplaud", "fr")
    assert taches.choisir_transcription({"transcripts": [{"source": "plaud", "text": "du cloud"}]})[1] == "plaud"
    assert taches.choisir_transcription({"transcripts": [{"source": "riffado", "text": " \0 "}], "transcript": None}) is None


def test_transcription_affichee_telle_quelle(tmp_path):
    sortie = tmp_path / "x.pdf"
    texte = ("# T\n\n## Transcription\n\n<script>alerte()</script> **pas du gras** # pas un titre. "
             + "Une phrase assez longue. " * 400)
    documents.ecrire_pdf(texte, "T", sortie)
    with fitz.open(sortie) as pdf:
        lu = " ".join(p.get_text() for p in pdf)
        assert pdf.page_count > 2 and "<script>" in lu and "**pas du gras**" in lu


def test_postgresql_accepte_la_source_plaud():
    from importlib import import_module
    avant = import_module("migrations.0019_source_remarkable").SOURCES_DOC
    assert import_module("migrations.0022_source_plaud").SOURCES_DOC == (*avant, "plaud")


# ─── Voxtral ────────────────────────────────────────────────────────────────────────────────────────

async def test_sans_transcription_voxtral_et_son_efface(base, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e = await _un(base)
    assert e.statut == "a_transcrire" and await _tous(base, Document) == []
    vus: list[Path] = []

    async def voxtral(son, **k):
        vus.append(Path(son))
        assert Path(son).read_bytes() == SON and Path(son).suffix == ".mp3"
        return "Bonjour, on commande."
    monkeypatch.setattr(transcription_service, "transcribe", voxtral)
    assert (await taches.transcrire(e.id))["message"] == "Transcription prête."
    assert not vus[0].exists() and not vus[0].parent.exists()
    e = await _un(base)
    assert e.statut == "transcrit" and e.origine_texte == "voxtral"
    (doc,) = await _tous(base, Document)
    assert "on commande" in doc.texte_extrait
    # Celle d'OpenPlaud arrive plus tard : elle remplace, sans doublon.
    faux.poser("r1", texte="Transcription d'OpenPlaud.")
    await _synchro(base)
    assert (await _un(base)).origine_texte == "openplaud" and len(await _tous(base, Document)) == 1


async def test_voxtral_en_panne_son_efface_et_essais_comptes(base, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e, vus = await _un(base), []

    async def voxtral(son, **k):
        vus.append(Path(son))
        raise transcription_service.TranscriptionError("Voxtral est arrêté")
    monkeypatch.setattr(transcription_service, "transcribe", voxtral)
    for _ in range(taches.TENTATIVES_MAX):
        await taches.transcrire(e.id)
    e = await _un(base)
    assert e.statut == "erreur" and e.erreur == "Voxtral est arrêté" and not any(v.exists() for v in vus)


BOUCLE = "On commence la réunion. " + "et donc on continue comme ça " * 60


async def test_en_boucle_signalee_tout_de_suite_sans_nouvel_essai(base, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)

    async def voxtral(son, **k):
        raise transcription_service.TranscriptionEnBoucle(4, 9)
    monkeypatch.setattr(transcription_service, "transcribe", voxtral)
    await taches.transcrire((await _un(base)).id)
    e = await _un(base)
    assert e.statut == "erreur" and e.tentatives == 1 and "partie 4 sur 9" in e.erreur and e.transcription is None


@pytest.mark.parametrize("origine", ["voxtral", "geco", "openplaud", "plaud"])
async def test_ancienne_transcription_en_boucle_se_refait_sans_perdre_le_texte(base, client, faux, monkeypatch, origine):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e = await _un(base)
    e.transcription, e.origine_texte, e.statut = BOUCLE, origine, "transcrit"
    e.locuteurs = {"Participant 1": "Camille"}
    await base.commit()
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: True)
    url = f"/api/plaud/enregistrements/{e.id}"
    assert (await client.get(url)).json()["transcription_en_boucle"] is True
    assert (await client.post(f"{url}/transcrire")).status_code == 202
    assert (await _un(base)).statut == "transcrit"            # le planificateur ne la reprendra pas de lui-même
    rendu = {"texte": ""}

    async def voxtral(son, **k):
        if rendu["texte"] is None:
            raise transcription_service.TranscriptionError("Voxtral est arrêté")
        return rendu["texte"]
    monkeypatch.setattr(transcription_service, "transcribe", voxtral)
    for texte in ("", None):                                  # ni silence ni panne n'effacent l'ancien texte
        rendu["texte"] = texte
        await taches.transcrire(e.id)
        e = await _un(base)
        assert e.transcription == BOUCLE and e.statut == "transcrit" and e.erreur
    rendu["texte"] = "On commence la réunion, puis le budget."
    await taches.transcrire(e.id)
    e = await _un(base)
    assert e.transcription == rendu["texte"] and e.erreur is None and e.locuteurs == {}
    assert (await client.get(url)).json()["transcription_en_boucle"] is False


async def test_transcription_a_trous_se_refait(base, client, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e = await _un(base)
    e.transcription, e.origine_texte, e.statut = f"Bonjour.\n\n{transcription_service.PASSAGE_PERDU}", "geco", "transcrit"
    await base.commit()
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: True)
    url = f"/api/plaud/enregistrements/{e.id}"
    fiche = (await client.get(url)).json()
    assert fiche["transcription_a_trous"] is True and fiche["transcription_en_boucle"] is False
    assert (await client.post(f"{url}/transcrire")).status_code == 202


async def test_texte_en_boucle_de_la_source_jamais_pris(base, faux):
    """OpenPlaud a rendu deux réunions en boucle (21/12/2026) : on transcrit le son, et ce texte ne revient pas."""
    assert taches.choisir_transcription({"transcripts": [{"source": "riffado", "text": BOUCLE},
                                                         {"source": "plaud", "text": "Le budget est voté."}]})[1] == "plaud"
    faux.poser("r1", texte=BOUCLE, resume=False)
    await _synchro(base)
    e = await _un(base)
    assert e.statut == "a_transcrire" and e.transcription is None
    e.transcription, e.origine_texte, e.statut = "Le budget est voté.", "voxtral", "transcrit"
    await base.commit()
    async with openplaud.ClientPlaud(URL, CLE) as p:
        assert await taches.relire(base, p, e.id)
    e = await _un(base)
    assert e.transcription == "Le budget est voté." and e.origine_texte == "voxtral" and e.statut == "transcrit"


# ─── Tâche et planificateur ─────────────────────────────────────────────────────────────────────────

async def test_pc_eteint_n_est_pas_une_erreur_mais_une_cle_refusee_si(base, faux):
    faux.poser("r1")
    assert (await taches.handler_synchro(_Ctx()))["statut"] == "ok"
    faux.eteint = True
    assert (await taches.handler_synchro(_Ctx()))["statut"] == "injoignable"
    (c,) = await _tous(base, PlaudConnecteur)
    assert c.dernier_etat == "injoignable" and c.derniere_synchro is not None
    faux.eteint = False
    c.cle_chiffree = crypto.encrypt("op_revoquee")
    await base.commit()
    with pytest.raises(classement_echecs.EchecAttendu):
        await taches.handler_synchro(_Ctx())
    (c,) = await _tous(base, PlaudConnecteur)
    assert c.dernier_etat == "cle_refusee"


async def test_planifier(base, faux, monkeypatch):
    allume = {"oui": False}

    async def joignable(url):
        return allume["oui"]
    monkeypatch.setattr(openplaud, "joignable", joignable)
    await taches.planifier()
    (c,) = await _tous(base, PlaudConnecteur)
    assert c.dernier_etat == "injoignable" and await _tous(base, Job) == []
    allume["oui"] = True
    await taches.planifier()
    assert await _tous(base, Job) == []            # pas avant l'intervalle
    c.dernier_essai = datetime.now(UTC) - timedelta(minutes=16)
    await base.commit()
    await taches.planifier()
    await taches.planifier()
    assert [j.type for j in await _tous(base, Job)] == ["plaud_synchro"]
    (c,) = await _tous(base, PlaudConnecteur)
    c.dernier_etat, c.dernier_essai = "cle_refusee", None
    await base.commit()
    await taches.planifier()
    (c,) = await _tous(base, PlaudConnecteur)
    assert c.dernier_essai is None                 # clé refusée : on n'insiste pas


async def test_planifier_une_transcription_a_la_fois_et_pause_ia(base, faux, monkeypatch):
    for i in range(3):
        faux.poser(f"r{i}", texte=None, resume=False)
    await _synchro(base)
    for e in await _tous(base, PlaudEnregistrement):
        e.prochain_essai = datetime.now(UTC) - timedelta(minutes=1)
    (c,) = await _tous(base, PlaudConnecteur)
    c.dernier_etat, c.dernier_essai = "ok", datetime.now(UTC)
    await base.commit()
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: True)
    monkeypatch.setattr(runtime_config, "lots_ia_hors_plage", lambda: False)
    monkeypatch.setattr(runtime_config, "ia_en_pause", lambda: True)
    await taches.planifier()
    assert await _tous(base, Job) == []
    monkeypatch.setattr(runtime_config, "ia_en_pause", lambda: False)
    await taches.planifier()
    await taches.planifier()
    assert [j.type for j in await _tous(base, Job)] == ["plaud_transcription"]
    assert "secours_geco" not in (await _tous(base, Job))[0].parametres   # planificateur : jamais relayé


# ─── Routes ─────────────────────────────────────────────────────────────────────────────────────────

async def test_reglages_la_cle_ne_ressort_jamais(db_session, client, faux):
    corps = {"url": URL + "/", "actif": True, "intervalle_minutes": 15}
    assert (await client.put("/api/plaud/reglages", json=corps)).status_code == 400
    publique = {**corps, "url": "http://93.184.216.34", "cle": CLE}
    assert (await client.put("/api/plaud/reglages", json=publique)).status_code == 400
    r = await client.put("/api/plaud/reglages", json={**corps, "cle": CLE})
    assert r.status_code == 200 and r.json()["reglages"]["cle_definie"] and r.json()["reglages"]["url"] == URL
    faux.poser("r1")
    t = await client.post("/api/plaud/reglages/tester")
    assert t.json()["ok"] and "1 enregistrement" in t.json()["message"]
    textes = [r.text, t.text, (await client.get("/api/plaud/reglages")).text, (await client.get("/api/plaud/enregistrements")).text]
    assert not any(CLE in x for x in textes)
    (c,) = await _tous(db_session, PlaudConnecteur)
    assert CLE not in c.cle_chiffree
    # Autre adresse sans la clé : refusé, sinon l'ancienne clé partirait vers un serveur inconnu.
    r = await client.put("/api/plaud/reglages", json={**corps, "url": "http://192.168.42.99:3002"})
    assert r.status_code == 400 and "ressaisis" in r.json()["detail"]
    assert (await client.put("/api/plaud/reglages", json={**corps, "actif": False})).json()["reglages"]["actif"] is False
    assert (await client.delete("/api/plaud/reglages")).json() == {"supprime": True}
    assert (await client.post("/api/plaud/synchroniser")).status_code == 409


async def test_liste_recherche_et_fiche(base, client, faux):
    faux.poser("r1")
    faux.poser("r2", titre="100 % zinc", texte="Le toit.", recorded_at="2026-12-05T09:00:00Z")
    await _synchro(base)
    d = (await client.get("/api/plaud/enregistrements")).json()
    assert [e["titre"] for e in d["enregistrements"]] == ["100 % zinc", "Point chantier"] and d["total"] == 2
    assert d["enregistrements"][0]["actions_a_valider"] == 2
    for q, attendu in (("chaudière commande", 1), ("100 %", 1), ("%", 1), ("introuvable", 0)):
        assert (await client.get("/api/plaud/enregistrements", params={"q": q})).json()["total"] == attendu, q
    f = (await client.get(f"/api/plaud/enregistrements/{d['enregistrements'][1]['id']}")).json()
    assert f["points_cles"] == ["Budget validé"] and f["transcription"].startswith("Bonjour") and len(f["actions"]) == 2
    assert (await client.get(f"/api/plaud/enregistrements/{uuid.uuid4()}")).status_code == 404
    assert (await client.get("/api/plaud/enregistrements/pas-un-id")).status_code == 404
    assert (await client.post("/api/plaud/synchroniser")).status_code == 202
    assert (await client.post("/api/plaud/synchroniser")).status_code == 409


async def test_ecouter_avec_portion(base, client, faux, monkeypatch):
    faux.poser("r1")
    await _synchro(base)
    url = f"/api/plaud/enregistrements/{(await _un(base)).id}/audio"
    r = await client.get(url)
    assert r.status_code == 200 and r.content == SON and r.headers["content-type"] == "audio/mpeg"
    r = await client.get(url, headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == SON[10:20] and r.headers["content-range"] == f"bytes 10-19/{len(SON)}"
    # OpenPlaud annonce « audio/mpeg » pour de l'Ogg : le navigateur reçoit le vrai type.
    monkeypatch.setitem(globals(), "SON", b"OggS" + SON)
    for entetes in ({}, {"Range": "bytes=0-"}):
        r = await client.get(url, headers=entetes)
        assert r.content == SON and r.headers["content-type"] == "audio/ogg"
    del faux.fiches["r1"]
    assert (await client.get(url)).status_code == 404
    faux.eteint = True
    r = await client.get(url)
    assert r.status_code == 503 and CLE not in r.text


async def test_relire_et_transcrire_a_la_demande(base, client, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    url = f"/api/plaud/enregistrements/{(await _un(base)).id}"
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: False)
    assert (await client.post(f"{url}/transcrire")).status_code == 409
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: True)
    assert (await client.post(f"{url}/transcrire")).status_code == 202
    assert (await client.post(f"{url}/transcrire")).status_code == 409
    assert (await client.get(url)).json()["transcription_en_cours"] is True
    faux.poser("r1")
    assert (await client.post(f"{url}/relire")).json()["statut"] == "transcrit"
    assert (await client.post(f"{url}/transcrire")).status_code == 409
    faux.eteint = True
    assert (await client.post(f"{url}/relire")).status_code == 503


@pytest.mark.parametrize("bouton, role, vers_geco", [("geco", "admin", True), ("local", "admin", False), ("geco", "utilisateur", False)])
async def test_transcrire_suit_le_bouton_ia(base, client, faux, monkeypatch, bouton, role, vers_geco):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)

    async def en_base():
        return bouton
    monkeypatch.setattr(plaud_routes, "destination_en_base", en_base)
    monkeypatch.setattr(audit, "role_courant", lambda: role)
    monkeypatch.setattr(audit, "auteur_courant", lambda: "personne-fictive")
    monkeypatch.setattr(transcription_service, "is_enabled", lambda: not vers_geco)   # GECO n'a pas besoin de Voxtral
    assert (await client.post(f"/api/plaud/enregistrements/{(await _un(base)).id}/transcrire")).status_code == 202
    (job,) = await _tous(base, Job)
    assert (job.parametres.get("model") == "geco/transcription") is vers_geco
    assert (job.parametres.get("origine") == "GECO") is vers_geco
    # Bouton sur IA LOCAL : relais permis si PC-GAME n'y arrive pas, pour l'administrateur seul.
    assert (job.parametres.get("secours_geco") is True) is (role == "admin" and bouton == "local")


async def test_transcription_relayee_dite_faite_par_geco(base, faux, monkeypatch):
    from services import geco_secours
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e, messages = await _un(base), []

    async def relayee(son, *, garde_geco, progres):
        assert garde_geco is None
        await progres(0, 2)
        geco_secours._SECOURS.get().utilise = True
        await progres(1, 2)
        return "Bonjour."

    async def report(pct, message):
        messages.append(message)
    monkeypatch.setattr(transcription_service, "transcribe", relayee)
    with geco_secours.ouvrir("job:plaud_transcription"):
        await taches.transcrire(e.id, report)
    assert (await _un(base)).origine_texte == "geco"
    assert "Voxtral" in messages[1] and "PC-GAME est occupé : IA GECO" in messages[2]


async def test_transcription_geco_garde_relue_et_origine(base, faux, monkeypatch):
    faux.poser("r1", texte=None, resume=False)
    await _synchro(base)
    e, controles = await _un(base), []

    async def controle(type_job, p, *a):
        controles.append((type_job, p["model"]))

    async def geco(son, *, garde_geco, progres):
        await progres(0, 2)
        assert await garde_geco() is None
        return "Bonjour."
    monkeypatch.setattr(modeles_externes, "controle_job", controle)
    monkeypatch.setattr(transcription_service, "transcribe", geco)
    ctx = _Ctx()
    ctx.type, ctx.parametres = taches.TRANSCRIPTION, {"enregistrement_id": str(e.id), "model": "geco/transcription", "origine": "GECO"}
    await taches.handler_transcription(ctx)
    assert controles == [("plaud_transcription", "geco/transcription")] and (await _un(base)).origine_texte == "geco"
    (doc,) = await _tous(base, Document)
    assert "IA GECO" in doc.texte_extrait


# ─── Actions → tâches ───────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def dav(monkeypatch):
    f = FauxDav()
    monkeypatch.setattr(carnet, "TRANSPORT", httpx.MockTransport(f))
    return f


async def _camille(db, app) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub="c", nom="Camille", role="admin", identifiant="camille")
    db.add(u)
    await db.flush()
    app.dependency_overrides[acces.exiger_utilisateur] = lambda: u
    return u


async def test_action_en_tache_une_seule_fois(base, client, test_app, faux, dav):
    faux.poser("r1")
    await _synchro(base)
    runtime_config._overrides["oidc_redirect_uri"] = "https://ged.exemple.test/api/auth/retour"
    u = await _camille(base, test_app)
    avant = len(dav.dav)
    a, _b = await documents.actions_de(base, (await _un(base)).id)
    url = f"/api/plaud/actions/{a.id}"
    assert (await client.post(f"{url}/tache")).status_code == 409   # pas encore de liste
    compte = DavCompte(utilisateur_id=u.id, libelle="S", url_caldav="https://dav.exemple.test/", identifiant="camille",
                       secret_chiffre=crypto.encrypt("fictif"), tls_verifier=True, collections=[])
    base.add(compte)
    await base.flush()
    base.add(TacheListe(utilisateur_id=u.id, dav_compte_id=compte.id, url=LISTE, libelle="Maison", defaut=True))
    await base.commit()
    assert len(dav.dav) == avant                   # aucune tâche sans clic
    for _ in range(2):
        assert (await client.post(f"{url}/tache")).json()["etat"] == "creee"
    (t,) = await _tous(base, Tache)
    assert len(dav.dav) == avant + 1 and t.titre == "Commander la chaudière"
    assert "Point chantier" in t.description and "https://ged.exemple.test/ged?doc=" in t.description
    # Le serveur l'a déjà (réponse perdue la première fois) : pas de seconde tâche, pas d'erreur.
    a = await base.get(PlaudAction, a.id)
    a.etat = "proposee"
    await base.commit()
    assert (await client.post(f"{url}/tache")).json()["etat"] == "creee"
    assert len(dav.dav) == avant + 1
    assert (await client.put(f"{url}/ecartee", json={"ecartee": True})).status_code == 409


async def test_action_ecartee_ne_revient_pas(base, client, faux):
    faux.poser("r1")
    await _synchro(base)
    eid = (await _un(base)).id
    a, _b = await documents.actions_de(base, eid)
    assert (await client.put(f"/api/plaud/actions/{a.id}/ecartee", json={"ecartee": True})).json()["etat"] == "ecartee"
    # Même action, autre casse et ponctuation ; l'autre a disparu ; une nouvelle arrive, en double.
    faux.poser("r1", actions=("COMMANDER la chaudiere.", "Payer l'acompte", "payer l'acompte"))
    await _synchro(base)
    assert [(x.texte, x.etat) for x in await documents.actions_de(base, eid)] == [
        ("Commander la chaudière", "ecartee"), ("Payer l'acompte", "proposee")]


# ─── Confidentialité et catégorie ───────────────────────────────────────────────────────────────────

def test_reserve_a_l_administrateur_et_interdit_aux_jetons():
    for methode, modele in (("GET", "/api/plaud/enregistrements"), ("PUT", "/api/plaud/reglages"),
                            ("GET", "/api/plaud/enregistrements/{eid}/audio"), ("POST", "/api/plaud/actions/{aid}/tache")):
        assert acces.classer(methode, modele) == acces.ADMIN
    assert "/api/plaud/*" in acces.INTERDIT_AUX_JETONS


async def test_un_partage_par_categorie_ne_montre_pas_une_reunion(base, faux):
    faux.poser("r1")
    await _synchro(base)
    (reunion,) = await _tous(base, Document)
    autre = Document(nom="cr.pdf", chemin="/x/cr.pdf", extension="pdf", hash_sha256="h", source="upload")
    base.add(autre)
    await base.flush()
    base.add_all([MetadonneeIA(document_id=d.id, categorie=categories.REUNION, entites={}) for d in (reunion, autre)])
    await base.commit()

    async def vus(type_, valeur):
        cond = acces_ouvertures.condition_visible([acces_ouvertures.Ouverture(type_, valeur)])
        return set((await base.execute(select(Document.nom).where(cond))).scalars())
    assert await vus("categorie", categories.REUNION) == {"cr.pdf"}
    assert await vus("document", str(reunion.id)) == {reunion.nom}


async def test_categorie_reunion_imposee_hors_du_prompt(base, faux):
    from services.extraction import ExtractionService
    faux.poser("r1")
    await _synchro(base)
    (doc,) = await _tous(base, Document)
    c = await ExtractionService(None, None, None)._classement_final(doc, {"categorie": "facture", "tags": []}, None, base)
    assert c["categorie"] == "réunion" and c["origine"] is None
    assert "réunion" not in categories.texte_liste() and "réunion" in await categories.valides_en_plus(base)
